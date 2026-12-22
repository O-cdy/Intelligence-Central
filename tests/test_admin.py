import json
import shutil
import threading
from datetime import datetime
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from news_board.admin import AdminApp, _stop_for_exit, due_slot, make_handler, request_allowed
from news_board.analyze import translation_instruction
from news_board.config import load_config
from news_board.discover import inspect_bytes
from news_board.feeds import parse_rss, propose_feed_id
from news_board.overlay import (
    OverlayError,
    add_feed,
    disable_feed,
    endpoint_targets,
    load_overlay,
    public_endpoints,
    read_model_keys,
    write_model_key,
)
from news_board.runner import Runner, idle_snapshot
from news_board.serve import browser_probe
from news_board.serve import make_handler as make_board_handler
from news_board.sources import UnknownSource, get_source
from news_board.store import begin_fire, connect, finish_fire, init_db, start_run

ROOT = Path(__file__).resolve().parents[1]

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Alerts</title>
  <entry>
    <title>Quake</title>
    <link href="https://Example.com/quake?utm_source=atom#x" rel="alternate"/>
    <published>2026-11-09T01:02:03Z</published>
    <summary>Short note</summary>
  </entry>
</feed>
"""

PAGE = b"""<html><head>
<link rel="alternate" type="application/rss+xml" title="Weather" href="/rss.xml">
</head><body>not a list</body></html>"""


def test_atom_entry_uses_href_and_iso_date():
    items = parse_rss(ATOM, "https://alerts.example.com/atom")
    assert items[0]["title"] == "Quake"
    assert items[0]["summary"] == "Short note"
    assert items[0]["published_at"] == "2026-11-09T01:02:03Z"
    assert items[0]["source_updated_at"] is None
    assert items[0]["canonical_url"] == "https://example.com/quake"


def test_html_alternate_link_is_a_candidate_and_plain_html_is_not():
    found = inspect_bytes(PAGE, "https://news.example.com/desk")
    assert found["kind"] == "links"
    assert found["candidates"][0]["url"] == "https://news.example.com/rss.xml"
    plain = inspect_bytes(b"<html><body>hello</body></html>", "https://news.example.com/")
    assert plain["kind"] == "none"


def test_feed_id_and_duplicate_url():
    assert propose_feed_id("https://www.Example.com/rss", set()) == "example_com"
    feeds = [{"id": "example_com", "name": "A", "url": "https://example.com/rss", "enabled": True}]
    with pytest.raises(OverlayError):
        add_feed(feeds, name="B", url="https://example.com/rss?utm_source=x")
    changed = disable_feed(feeds, "example_com")
    assert changed[0]["enabled"] is False
    assert changed[0]["url"] == "https://example.com/rss"


def test_settings_payload_never_contains_the_key(tmp_path: Path, monkeypatch):
    rows = [
        {
            "id": "one",
            "name": "甲",
            "models": ["model-a", "model-a2"],
            "base_url": "https://a.example/v1",
            "enabled": True,
        }
    ]
    shown = public_endpoints(rows, {"one": "hidden"})
    assert shown[0]["key_configured"] is True
    assert "api_key" not in shown[0]
    root = tmp_path
    (root / "templates").mkdir()
    (root / "prompts").mkdir()
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    for name in ("translate.md", "brief.md", "score.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)

    def client(method, url, *, timeout, headers, data=None, landed=None):
        assert method == "GET"
        if url.endswith("/desk"):
            return 200, PAGE
        return 200, ATOM

    app = AdminApp(root, client=client)
    assert app.discover("https://news.example.com/desk")["kind"] == "links"
    preview = app.preview("https://alerts.example.com/atom")
    assert preview["titles"] == ["Quake"]
    monkeypatch.delenv("NEWSBOARD_NEWAPI_API_KEY", raising=False)
    app.save_model(
        {
            "name": "甲",
            "base_url": "https://a.example/v1",
            "models": "model-a\nmodel-a2",
            "api_key": "key-a-secret",
            "timeout_seconds": 45,
            "max_tokens": 400,
            "temperature": 0.2,
            "retry_limit": 2,
        }
    )
    app.save_model(
        {
            "name": "乙",
            "base_url": "https://b.example/v1",
            "models": ["model-b"],
            "api_key": "key-b-secret",
            "timeout_seconds": 90,
            "max_tokens": 200,
            "temperature": 0,
            "retry_limit": 0,
        }
    )
    state = app.state()
    blob = json.dumps(state, ensure_ascii=False)
    assert "key-a-secret" not in blob
    assert "key-b-secret" not in blob
    by_name = {item["name"]: item for item in state["models"]}
    assert by_name["甲"]["models"] == ["model-a", "model-a2"]
    assert by_name["甲"]["base_url"] == "https://a.example/v1"
    assert by_name["乙"]["base_url"] == "https://b.example/v1"
    assert by_name["甲"]["key_configured"] is True
    assert by_name["甲"]["timeout_seconds"] == 45
    assert by_name["甲"]["max_tokens"] == 400
    assert by_name["乙"]["timeout_seconds"] == 90
    assert by_name["乙"]["retry_limit"] == 0
    factory = next(item for item in state["models"] if item["id"] == "default")
    assert factory["timeout_seconds"] == 60
    assert factory["max_tokens"] == 800
    targets = endpoint_targets(
        load_config(root / "config.yaml"), load_overlay(root), read_model_keys(root)
    )
    by_model = {item["model"]: item for item in targets}
    assert by_model["model-a"]["timeout_seconds"] == 45
    assert by_model["model-a"]["temperature"] == 0.2
    assert by_model["model-b"]["retry_limit"] == 0
    assert "default" not in {item["id"] for item in targets}
    with pytest.raises(OverlayError, match="密钥不再回显"):
        app.reveal_model({"id": by_name["甲"]["id"]})
    with pytest.raises(OverlayError, match="密钥不再回显"):
        app.reveal_model({"id": by_name["乙"]["id"]})
    monkeypatch.setenv("NEWSBOARD_NEWAPI_API_KEY", "env-key-for-test")
    blob = json.dumps(app.state(), ensure_ascii=False)
    assert "key-a-secret" not in blob
    assert "key-b-secret" not in blob
    assert "env-key-for-test" not in blob
    with pytest.raises(OverlayError, match="密钥不再回显"):
        app.reveal_model({"id": "default"})


def test_list_models_uses_the_typed_or_saved_key(tmp_path: Path):
    root = tmp_path
    (root / "templates").mkdir()
    (root / "prompts").mkdir()
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    seen = {}

    def client(method, url, *, timeout, headers, data=None, landed=None):
        seen["method"] = method
        seen["url"] = url
        seen["auth"] = headers.get("Authorization")
        assert timeout > 0
        assert data is None
        if "missing" in url:
            return 401, b"{}"
        body = {
            "data": [
                {"id": "gpt-4o-mini"},
                {"id": "gpt-4o-mini"},
                {"id": "  "},
                "deepseek-ai/DeepSeek-V4-Flash",
                {"name": "skip"},
            ]
        }
        return 200, json.dumps(body).encode()

    app = AdminApp(root, client=client)
    found = app.list_models({"base_url": "https://a.example/v1/", "api_key": "typed-secret"})
    assert found["models"] == ["gpt-4o-mini", "deepseek-ai/DeepSeek-V4-Flash"]
    assert seen["method"] == "GET"
    assert seen["url"] == "https://a.example/v1/models"
    assert seen["auth"] == "Bearer typed-secret"
    assert "typed-secret" not in json.dumps(found)
    with pytest.raises(OverlayError, match="先填写密钥"):
        app.list_models({"base_url": "https://a.example/v1", "api_key": ""})
    write_model_key(root, "kept", "saved-secret")
    again = app.list_models({"id": "kept", "base_url": "https://a.example/v1", "api_key": ""})
    assert again["models"][0] == "gpt-4o-mini"
    assert seen["auth"] == "Bearer saved-secret"
    assert "saved-secret" not in json.dumps(again)
    with pytest.raises(OverlayError, match="HTTP 401"):
        app.list_models({"base_url": "https://missing.example/v1", "api_key": "typed-secret"})


def test_feed_probe_reports_the_connection_and_delete_keeps_the_list_honest(tmp_path: Path):
    root = tmp_path
    (root / "templates").mkdir()
    (root / "prompts").mkdir()
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    for name in ("translate.md", "brief.md", "score.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)

    def client(method, url, *, timeout, headers, data=None, landed=None):
        assert method == "GET"
        if url.endswith("/desk"):
            return 200, PAGE
        if "down" in url:
            return 503, b""
        return 200, ATOM

    app = AdminApp(root, client=client)
    assert app.state()["source_types"] == [
        {"kind": "rss", "label": "RSS / Atom"},
        {"kind": "html_list", "label": "网页文章列表"},
        {"kind": "json_list", "label": "JSON 列表"},
        {"kind": "push", "label": "外部推送"},
        {"kind": "browser_list", "label": "浏览器列表（未启用）"},
    ]
    assert app.state()["feeds"][0]["kind"] == "rss"
    found = app.probe_feed({"url": "https://alerts.example.com/atom"})
    assert found["accepted"] is True
    assert found["titles"] == ["Quake"]
    assert "连接成功" in found["message"]
    linked = app.probe_feed({"url": "https://news.example.com/desk"})
    assert linked["accepted"] is False
    assert linked["candidates"][0]["url"] == "https://news.example.com/rss.xml"
    down = app.probe_feed({"url": "https://down.example/rss"})
    assert down["connected"] is False
    assert down["message"] == "连接失败：HTTP 503"
    with pytest.raises(UnknownSource):
        get_source("html")
    app.save_feed({"name": "甲", "url": "https://alerts.example.com/atom", "kind": "rss"})
    added = next(item for item in app.state()["feeds"] if item["name"] == "甲")
    assert added["kind"] == "rss"
    app.remove_feed({"id": added["id"]})
    assert all(item["id"] != added["id"] for item in app.state()["feeds"])


def _console_root(tmp_path: Path) -> Path:
    root = tmp_path / "board"
    (root / "templates").mkdir(parents=True)
    (root / "prompts").mkdir()
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    for name in ("translate.md", "brief.md", "score.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)
    return root


def _offline_client(method, url, *, timeout, headers, data=None, landed=None):
    raise AssertionError(f"console test must not touch the network: {method} {url}")


def test_task_plan_round_trip(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    appdata = tmp_path / "appdata"
    appdata.mkdir()
    monkeypatch.setenv("APPDATA", str(appdata))
    startup = tmp_path / "startup"
    app = AdminApp(root, client=_offline_client, startup_dir=startup)

    state = app.state()
    assert state["ok"] is True
    assert "feeds" in state and "models" in state and "factory_prompts" in state
    assert "prompts" not in state
    assert state["tasks"][0]["name"] == "每日轮询"
    assert state["tasks"][0]["next_text"] == "每天 08:00"
    assert state["tasks"][0]["last_status"] == ""
    assert state["launch_at_login"] is True
    assert state["job_types"] == [{"kind": "poll", "label": "轮询"}]
    assert state["poll_status"] == idle_snapshot()
    assert state["runs"] == []

    app.save_task(
        {
            "name": "每小时抓取",
            "kind": "poll",
            "schedule": {"freq": "hourly", "minute": 5},
            "scope": {"mode": "all_enabled", "feed_ids": []},
        }
    )
    stored = load_overlay(root)["tasks"]
    assert isinstance(stored, list)
    assert any(row["name"] == "每日轮询" for row in stored)
    by_name = {row["name"]: row for row in app.state()["tasks"]}
    assert "每日轮询" in by_name
    hourly = by_name["每小时抓取"]
    assert hourly["schedule"] == {"freq": "hourly", "minute": 5}
    assert hourly["next_text"] == "每小时第 5 分钟"
    assert hourly["enabled"] is True

    app.save_task_edit(
        {
            "id": hourly["id"],
            "name": "工作日抓取",
            "kind": "poll",
            "enabled": True,
            "schedule": {"freq": "weekdays", "time": "09:30"},
            "scope": {"mode": "selected", "feed_ids": ["ercc_echo_flash"]},
        }
    )
    edited = {row["id"]: row for row in app.state()["tasks"]}
    assert edited[hourly["id"]]["name"] == "工作日抓取"
    assert edited[hourly["id"]]["id"] == hourly["id"]
    assert edited[hourly["id"]]["next_text"] == "每个工作日 09:30"
    assert edited["daily"]["name"] == "每日轮询"
    app.stop_task({"id": hourly["id"]})
    stopped = {row["id"]: row for row in app.state()["tasks"]}
    assert stopped[hourly["id"]]["enabled"] is False
    assert stopped["daily"]["enabled"] is True

    conn = connect(load_config(root / "config.yaml").database)
    init_db(conn)
    begin_fire(conn, hourly["id"], "2026-11-10T08", "2026-11-10T08:05:00Z")
    finish_fire(conn, hourly["id"], "2026-11-10T08", "ok", "")
    begin_fire(conn, "daily", "2026-11-09", "2026-11-09T00:00:00Z")
    finish_fire(conn, "daily", "2026-11-09", "ok", "")
    begin_fire(conn, "daily", "2026-11-10", "2026-11-10T00:00:00Z")
    finish_fire(conn, "daily", "2026-11-10", "partial", "")
    for day in range(10, 19):
        start_run(conn, f"2026-11-{day}T00:00:00Z", task_id="daily", trigger="manual")
    conn.close()

    app.remove_task({"id": hourly["id"]})
    left = app.state()["tasks"]
    assert [row["name"] for row in left] == ["每日轮询"]
    assert left[0]["last_status"] == "partial"
    assert all(row["id"] != hourly["id"] for row in left)
    kept = connect(load_config(root / "config.yaml").database)
    fire = kept.execute(
        "SELECT status FROM task_fires WHERE task_id = ?",
        (hourly["id"],),
    ).fetchone()
    kept.close()
    assert fire["status"] == "ok"
    runs = app.state()["runs"]
    assert len(runs) == 8
    assert runs[0]["started_at"] == "2026-11-18T00:00:00Z"
    assert runs[0]["task_id"] == "daily"
    assert runs[0]["trigger"] == "manual"
    assert runs[0]["feeds"] == []

    app.set_launch(True)
    script = startup / "news-board-admin.cmd"
    assert script.is_file()
    assert list(appdata.rglob("news-board-admin.cmd")) == []
    app.set_launch(False)
    assert app.state()["launch_at_login"] is False
    assert load_overlay(root)["settings"]["launch_at_login"] is False
    assert not script.exists()
    assert list(appdata.rglob("news-board-admin.cmd")) == []
    assert [row["name"] for row in app.state()["tasks"]] == ["每日轮询"]


def test_busy_runner_refuses_poll_and_task_run(tmp_path: Path):
    root = _console_root(tmp_path)
    started = threading.Event()
    release = threading.Event()

    def worker(kind, task_id=""):
        started.set()
        release.wait(5)

    app = AdminApp(
        root,
        client=_offline_client,
        runner=Runner(worker),
        startup_dir=tmp_path / "startup",
    )
    app.runner.start("poll")
    assert started.wait(2)
    try:
        with pytest.raises(OverlayError, match="上一次还在跑"):
            app.run_poll()
        with pytest.raises(OverlayError, match="上一次还在跑"):
            app.run_task({"id": "daily"})
        assert app.runner.snapshot()["running"] is True
    finally:
        release.set()
        app.runner.join(2)


def test_stop_poll_asks_the_runner_to_pause(tmp_path: Path):
    root = _console_root(tmp_path)
    started = threading.Event()
    release = threading.Event()

    def worker(kind, task_id=""):
        started.set()
        release.wait(5)

    app = AdminApp(
        root,
        client=_offline_client,
        runner=Runner(worker),
        startup_dir=tmp_path / "startup",
    )
    with pytest.raises(OverlayError, match="现在没有在抓取"):
        app.stop_poll()
    app.runner.start("poll")
    assert started.wait(2)
    try:
        assert app.stop_poll()["message"] == "这一条结束后暂停"
        assert app.state()["poll_status"]["stopping"] is True
    finally:
        release.set()
        app.runner.join(2)


def test_empty_feed_list_goal_needs_visible_confirmation(tmp_path: Path):
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    payload = {"name": "全量任务", "enabled": True, "feed_ids": []}
    with pytest.raises(OverlayError, match="源名单为空"):
        app.save_goal(payload)
    with pytest.raises(OverlayError, match="源名单为空"):
        app.save_goal_edit({**payload, "id": "default"})
    app.save_goal({**payload, "confirm_all_feeds": True})
    app.save_goal({"name": "停用任务", "enabled": False, "feed_ids": []})
    app.save_goal({"name": "有源任务", "enabled": True, "feed_ids": ["ercc_echo_flash"]})
    row = next(goal for goal in app.state()["goals"] if goal["name"] == "停用任务")
    with pytest.raises(OverlayError, match="源名单为空"):
        app.enable_goal({"id": row["id"]})
    app.enable_goal({"id": row["id"], "confirm_all_feeds": True})
    enabled = next(goal for goal in app.state()["goals"] if goal["id"] == row["id"])
    assert enabled["enabled"]


def test_state_does_not_reinitialize_the_database(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")

    def refuse(conn):
        raise AssertionError("init_db must not run on the request path")

    monkeypatch.setattr("news_board.admin.init_db", refuse)
    assert app.state()["ok"] is True


def _admin_sources() -> str:
    parts = [(ROOT / "templates" / "admin.html").read_text(encoding="utf-8")]
    folder = ROOT / "web" / "admin"
    for path in sorted(folder.glob("*.js")):
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_admin_page_edits_both_goal_names():
    text = _admin_sources()
    assert "goal-name-en" in text
    assert "name_en" in text


def test_admin_page_confirms_before_saving_an_empty_feed_list():
    text = _admin_sources()
    assert "confirm_all_feeds" in text
    assert "源名单为空" in text


def test_due_slot_stays_blank_until_the_clock_reaches_it():
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("Asia/Shanghai")
    schedule = {"freq": "daily", "time": "08:00"}
    early = datetime(2026, 12, 1, 7, 0, tzinfo=zone)
    due = datetime(2026, 12, 1, 9, 0, tzinfo=zone)
    assert due_slot(schedule, "Asia/Shanghai", early) == ""
    assert due_slot(schedule, "Asia/Shanghai", due) == "2026-12-01"
    assert due_slot({}, "Asia/Shanghai", due) == ""


def test_state_reports_login_launch_support(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    monkeypatch.setattr("news_board.admin._startup_dir", lambda: tmp_path / "startup")
    assert app.state()["login_launch_supported"] is True
    monkeypatch.setattr("news_board.admin._startup_dir", lambda: None)
    assert app.state()["login_launch_supported"] is False


def test_admin_page_hides_login_launch_when_unsupported():
    page = (ROOT / "templates" / "admin.html").read_text(encoding="utf-8")
    script = (ROOT / "web" / "admin" / "tasks.js").read_text(encoding="utf-8")
    assert "launch-unsupported" in page
    assert "login_launch_supported" in script


def test_request_allowed_checks_host_and_origin():
    port = 19001
    assert request_allowed(f"127.0.0.1:{port}", "", port)
    assert request_allowed(f"localhost:{port}", f"http://127.0.0.1:{port}", port)
    assert request_allowed(f"127.0.0.1:{port}", f"http://localhost:{port}", port)
    assert not request_allowed(f"evil.com:{port}", "", port)
    assert not request_allowed("127.0.0.1:9999", "", port)
    assert not request_allowed("", "", port)
    assert not request_allowed(f"127.0.0.1:{port}", "http://evil.com", port)
    assert not request_allowed(f"127.0.0.1:{port}", "null", port)


def test_console_rejects_foreign_host_and_origin(tmp_path: Path):
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, port=port)

    def fetch(host: str, origin: str | None = None, method: str = "GET", path: str = "/api/state"):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.putrequest(method, path, skip_host=True)
        conn.putheader("Host", host)
        if origin is not None:
            conn.putheader("Origin", origin)
        conn.endheaders()
        response = conn.getresponse()
        status, body = response.status, response.read()
        conn.close()
        return status, body

    try:
        assert fetch(f"evil.com:{port}")[0] == 403
        assert fetch(f"127.0.0.1:{port}", origin="http://evil.com")[0] == 403
        assert fetch(f"127.0.0.1:{port}", origin="null")[0] == 403
        status, body = fetch(f"127.0.0.1:{port}")
        assert status == 200
        assert json.loads(body)["ok"] is True
        status, body = fetch(f"localhost:{port}", origin=f"http://127.0.0.1:{port}")
        assert status == 200
        foreign = fetch(f"127.0.0.1:{port}", origin="http://evil.com", method="POST", path="/api/x")
        assert foreign[0] == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_browser_probe_is_quiet(capsys, tmp_path: Path):
    assert browser_probe("/json/version")
    assert browser_probe("/json/list?x=1")
    assert not browser_probe("/api/state")
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, port=port)
    board = ThreadingHTTPServer(("127.0.0.1", 0), make_board_handler(tmp_path))
    board_thread = threading.Thread(target=board.serve_forever, daemon=True)
    board_thread.start()

    def fetch(port: int, path: str, host: str | None = None):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        if host is None:
            conn.request("GET", path)
        else:
            conn.putrequest("GET", path, skip_host=True)
            conn.putheader("Host", host)
            conn.endheaders()
        response = conn.getresponse()
        status = response.status
        response.read()
        conn.close()
        return status

    try:
        assert fetch(port, "/json/version", f"127.0.0.1:{port}") == 404
        assert fetch(board.server_address[1], "/json/version") == 404
        captured = capsys.readouterr()
        assert "json/version" not in captured.out
        assert "json/version" not in captured.err
        assert "File not found" not in captured.err
    finally:
        server.shutdown()
        server.server_close()
        board.shutdown()
        board.server_close()
        thread.join(timeout=5)
        board_thread.join(timeout=5)


def test_exit_helper_asks_a_busy_runner_to_pause(tmp_path: Path):
    root = _console_root(tmp_path)
    started = threading.Event()
    release = threading.Event()

    def worker(kind, task_id=""):
        started.set()
        release.wait(5)

    app = AdminApp(
        root,
        client=_offline_client,
        runner=Runner(worker),
        startup_dir=tmp_path / "startup",
    )
    app.runner.start("poll")
    assert started.wait(2)
    try:
        _stop_for_exit(app.runner)
        assert app.runner.snapshot()["stopping"] is True
    finally:
        release.set()
        app.runner.join(2)


def test_exit_helper_is_quiet_when_idle(tmp_path: Path):
    root = _console_root(tmp_path)
    app = AdminApp(
        root,
        client=_offline_client,
        runner=Runner(lambda kind, task_id="": None),
        startup_dir=tmp_path / "startup",
    )
    _stop_for_exit(app.runner)
    assert app.runner.snapshot()["running"] is False


def test_admin_page_has_poll_button_and_no_external_script():
    page = (ROOT / "templates" / "admin.html").read_text(encoding="utf-8")
    sources = _admin_sources()
    assert "立即抓取" in page
    assert "新建" in page
    assert "测试连接" in sources
    assert "保存参数" not in page
    assert "添加订阅" not in page
    assert "共用密钥" not in page
    assert "尝试顺序" not in page
    assert "确认删除" in sources
    assert 'id="save-new"' not in page
    assert 'src="/web/admin/app.js"' in page
    assert "reveal" not in sources
    assert "每日轮询" in page
    assert "登录后自动运行" in page
    assert "每个工作日" in page
    assert "定时任务" in page
    assert "目标任务" in page
    assert "指标" in page
    assert 'id="admin-tabs"' in page
    assert 'id="nav"' not in page
    assert "概览" in page
    assert 'data-view="prompts"' not in page
    assert 'data-panel="prompts"' not in page
    assert "保存提示词" not in page
    assert "factory_prompts" in sources
    assert "命中词自己填写" in sources
    assert "订阅源和指标" in sources
    assert "失败就换下一个" in sources
    header, rest = page.split('data-panel="overview"', 1)
    overview = rest.split('data-panel="tasks"', 1)[0]
    assert "立即抓取" not in header
    assert 'id="poll"' in overview
    assert "登录后自动运行" not in overview
    assert "暂停" in page
    assert 'id="nav-collapse"' not in page
    assert "#9f3d2b" not in page
    assert "#1c1916" not in page
    assert 'id="feeds-list"' in page
    text = translation_instruction("译", "要点")
    assert "{title}" in text and "{content}" in text
    assert "不要判断国家" in text


def test_reveal_route_is_gone_and_state_has_no_secret(tmp_path: Path):
    root = _console_root(tmp_path)
    write_model_key(root, "one", "hidden-secret")
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, port=port)
    try:
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(
            "POST",
            "/api/models/reveal",
            body=json.dumps({"id": "one"}),
            headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        body = json.loads(response.read().decode("utf-8"))
        conn.close()
        assert response.status == 410
        assert "hidden-secret" not in json.dumps(body)
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/state", headers={"Host": f"127.0.0.1:{port}"})
        state = json.loads(conn.getresponse().read().decode("utf-8"))
        conn.close()
        assert "hidden-secret" not in json.dumps(state)
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/../config.yaml", headers={"Host": f"127.0.0.1:{port}"})
        assert conn.getresponse().status == 404
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_platform_models_come_from_control_plane(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    monkeypatch.setattr(
        "news_board.platform_link.platform_status",
        lambda news_root: {"ok": True, "online": True, "detail": ""},
    )
    monkeypatch.setattr(
        "news_board.platform_link.list_platform_providers",
        lambda news_root: {
            "ok": True,
            "online": True,
            "items": [
                {
                    "id": "prov-1",
                    "name": "底座模型",
                    "models": ["alpha", "beta"],
                    "default_model": "alpha",
                    "has_key": True,
                    "key_tail": "••••tail",
                }
            ],
            "detail": "",
        },
    )
    listed = app.platform_providers()
    assert listed["items"][0]["models"] == ["alpha", "beta"]
    assert "api_key" not in listed["items"][0]


def test_offline_poll_keeps_readonly_local_keys(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    key_file = root / "var" / "model-keys.json"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text('{"one": "local-secret"}\n', encoding="utf-8")
    before = key_file.read_text(encoding="utf-8")
    monkeypatch.setattr(
        "news_board.platform_link.platform_status",
        lambda news_root: {"ok": False, "online": False, "detail": "底座控制面未启动"},
    )
    from news_board.platform_link import resolve_targets

    targets, note = resolve_targets(root, [{"id": "one", "model": "m", "api_key": "local-secret"}])
    assert note == ""
    assert targets[0]["api_key"] == "local-secret"
    assert key_file.read_text(encoding="utf-8") == before


def test_bound_provider_without_fallback_writes_skip_note(tmp_path: Path, monkeypatch):
    root = _console_root(tmp_path)
    (root / "templates").mkdir(exist_ok=True)
    shutil.copy(ROOT / "templates" / "board.html", root / "templates" / "board.html")
    for name in ("translate.md", "brief.md", "score.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)
    from news_board.platform_link import OFFLINE_SKIP, write_bindings
    from news_board.poll import execute
    from news_board.store import connect, list_recent_runs

    write_bindings(root, {"goal-1": {"provider_id": "prov-1", "model": "alpha"}})
    monkeypatch.setattr(
        "news_board.platform_link.platform_status",
        lambda news_root: {"ok": False, "online": False, "detail": "底座控制面未启动"},
    )
    from news_board.platform_link import resolve_targets

    targets, note = resolve_targets(root, [])
    assert note == OFFLINE_SKIP
    config = load_config(root / "config.yaml")
    execute(
        config,
        client=_offline_client,
        environ={},
        now="2026-12-21T00:00:00Z",
        targets=targets,
        only_feed_ids=set(),
        trigger="manual",
        route_note=note,
    )
    conn = connect(config.database)
    try:
        runs = list_recent_runs(conn, limit=1)
    finally:
        conn.close()
    blob = json.dumps(runs, ensure_ascii=False)
    assert OFFLINE_SKIP in blob


def test_admin_static_assets_send_no_cache(tmp_path: Path):
    root = _console_root(tmp_path)
    (root / "web" / "admin").mkdir(parents=True)
    (root / "web" / "admin" / "app.js").write_text("export {}\n", encoding="utf-8")
    app = AdminApp(root, client=_offline_client, startup_dir=tmp_path / "startup")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, port=port)
    try:
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/web/admin/app.js", headers={"Host": f"127.0.0.1:{port}"})
        response = conn.getresponse()
        response.read()
        conn.close()
        assert response.status == 200
        assert response.getheader("Cache-Control") == "no-cache"
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
        page = conn.getresponse()
        page.read()
        conn.close()
        assert page.getheader("Cache-Control") == "no-cache"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_board_static_assets_send_no_cache(tmp_path: Path):
    (tmp_path / "board.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "app.js").write_text("export {}\n", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_board_handler(tmp_path))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/board.html")
        page = conn.getresponse()
        page.read()
        conn.close()
        assert page.status == 200
        assert page.getheader("Cache-Control") == "no-cache"
        conn = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        conn.request("GET", "/app.js")
        script = conn.getresponse()
        script.read()
        conn.close()
        assert script.getheader("Cache-Control") == "no-cache"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
