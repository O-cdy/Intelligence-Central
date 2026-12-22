import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from news_board import http, poll
from news_board.config import load_config
from news_board.poll import LockHeld, acquire_lock, execute, main, release_lock
from news_board.store import connect

ROOT = Path(__file__).parents[1]
ARTICLE = "https://example.com/storm"
FEED_A = "https://feeds.example/a"
FEED_B = "https://feeds.example/b"
MODEL = {
    "country_code": "US",
    "title_zh": "风暴造成停电",
    "title_en": "Storm causes outages",
    "summary_zh": "德克萨斯多地停电。",
    "summary_en": "Outages spread across Texas.",
    "score": 4,
    "reason": "停电",
    "topics": ["outage"],
    "schema": 1,
    "relevance": "related",
    "item_kind": "news",
    "evidence_ok": "yes",
    "basis": "",
    "body_zh": "风暴造成停电。德克萨斯多地停电。",
}


def rss(link: str, title: str = "Storm hits Texas") -> bytes:
    return f"""<?xml version="1.0"?>
<rss><channel><item>
<title>{title}</title>
<link>{link}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>Heavy rain and outages spread across the Texas grid tonight.</description>
</item></channel></rss>""".encode()


def article() -> bytes:
    text = "洪水导致大面积停电。" * 40
    return f"<html><body><article>{text}</article></body></html>".encode()


def envelope(payload: dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()


def posted(raw: bytes) -> str:
    data = json.loads(raw)
    return "\n".join(message["content"] for message in data["messages"])


class FakeNet:
    def __init__(self, pages: dict, model: bytes | None = None, fail: set[str] | None = None):
        self.pages = pages
        self.model = model
        self.fail = fail or set()
        self.gets: list[str] = []
        self.posts: list[bytes] = []

    def __call__(self, method, url, *, timeout, headers, data=None, landed=None):
        if url in self.fail:
            raise http.HttpFailure("HTTP 500")
        if method == "GET":
            self.gets.append(url)
            return self.pages[url]
        self.posts.append(data or b"")
        model = self.model(data) if callable(self.model) else self.model
        return 200, model or b"{}"


def board_config(tmp_path: Path):
    loaded = load_config(ROOT / "config.yaml")
    return replace(
        loaded,
        database=tmp_path / "board.sqlite",
        board=tmp_path / "board.html",
        logs=tmp_path / "logs",
        lock=tmp_path / "poll.lock",
        prompt_path=ROOT / "prompts" / "translate.md",
        feeds=tuple(feed for feed in loaded.feeds[:2]),
    )


def use_model(config):
    from news_board.store import init_db

    conn = connect(config.database)
    init_db(conn)
    conn.execute("UPDATE goals SET read_with_model = 1, wants_brief = 1")
    conn.commit()
    conn.close()


def test_cap_threat_score_only_lowers_a_disaster_threat():
    from news_board.poll import _cap_threat_score

    parsed = {"score": 80, "basis": "happened"}
    _cap_threat_score("disaster", parsed)
    assert parsed == {"score": 80, "basis": "happened"}
    parsed = {"score": 80, "basis": "threat"}
    _cap_threat_score("disaster", parsed)
    assert parsed["score"] == 40
    parsed = {"score": 80, "basis": "already"}
    _cap_threat_score("disaster", parsed)
    assert parsed["score"] == 80
    assert parsed["basis"] == ""
    parsed = {"score": 80, "basis": "threat"}
    _cap_threat_score("default", parsed)
    assert parsed["score"] == 80


def test_failed_feed_still_writes_the_board(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(MODEL),
        fail={FEED_B},
    )
    use_model(config)
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"][0]["id"] == "b"
    assert snapshot["items"][0]["topics"] == []
    assert snapshot["items"][0]["score"] is None
    assert snapshot["items"][0]["readings"]["default"]["topics"] == [
        {"id": "outage", "name": "停电", "name_en": "Outage"}
    ]
    assert "风暴造成停电" in (tmp_path / "board.html").read_text(encoding="utf-8")
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 0


def test_stale_lock_from_dead_pid_is_reclaimed(tmp_path: Path, monkeypatch):
    lock = tmp_path / "poll.lock"
    lock.write_text("999999", encoding="utf-8")
    monkeypatch.setattr(poll, "_pid_alive", lambda pid: False)
    fd = acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == str(os.getpid())
    release_lock(fd, lock)
    assert not lock.exists()


def test_live_pid_lock_is_still_held(tmp_path: Path):
    lock = tmp_path / "poll.lock"
    lock.write_text(str(os.getpid()), encoding="utf-8")
    with pytest.raises(LockHeld):
        acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == str(os.getpid())


def test_invalid_lock_content_is_still_held(tmp_path: Path):
    lock = tmp_path / "poll.lock"
    lock.write_text("held", encoding="utf-8")
    with pytest.raises(LockHeld):
        acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == "held"


def test_execute_trims_snapshot_to_export_window(tmp_path: Path):
    config = replace(board_config(tmp_path), export_days=2)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    old_link = "https://example.com/old-storm"
    feed_body = f"""<?xml version="1.0"?>
<rss><channel>
<item><title>New storm</title><link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate><description>rain</description></item>
<item><title>Old storm</title><link>{old_link}</link>
<pubDate>Thu, 29 Oct 2026 01:00:00 GMT</pubDate><description>rain</description></item>
</channel></rss>""".encode()
    net = FakeNet(
        {FEED_A: (200, feed_body), ARTICLE: (200, article()), old_link: (200, article())}
    )
    execute(config, client=net, environ={}, now="2026-11-09T02:00:00Z")
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["export_days"] == 2
    assert {item["title"] for item in snapshot["items"]} == {"New storm"}
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 2
    conn.close()


def test_missing_key_keeps_the_rss_title_and_second_run_refreshes_time(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(config, client=net, environ={}, now="2026-11-09T01:00:00Z")
    html = (tmp_path / "board.html").read_text(encoding="utf-8")
    assert "Storm hits Texas" in html
    assert ARTICLE in html
    assert net.posts == []
    execute(config, client=net, environ={}, now="2026-11-09T02:00:00Z")
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["generated_at"] == "2026-11-09T02:00:00Z"
    assert net.posts == []
    conn = connect(config.database)
    count = conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
    assert count == 1


def test_model_failure_keeps_the_item_and_the_title_country(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, b"not-json")
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    html = (tmp_path / "board.html").read_text(encoding="utf-8")
    assert "Storm hits Texas" in html
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1
    row = conn.execute("SELECT country_code, score, status FROM analyses").fetchone()
    assert row["country_code"] == "US"
    assert row["score"] is None
    assert row["status"] == "pending"


def test_model_country_does_not_replace_the_title_country(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    wrong = dict(MODEL)
    wrong["country_code"] = "FR"
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(wrong),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute("SELECT country_code, score, title_zh FROM analyses").fetchone()
    assert row["country_code"] == "US"
    assert row["score"] is None
    assert row["title_zh"] == "风暴造成停电"
    scored = conn.execute("SELECT score FROM goal_readings").fetchone()
    assert scored["score"] == 4


def test_successful_analysis_is_not_sent_again(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 2
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 2
    sent = b" ".join(net.posts)
    assert "字段只有 body_zh".encode() not in sent
    conn = connect(config.database)
    row = conn.execute("SELECT status, title_zh, body_zh FROM analyses").fetchone()
    assert row["status"] == "ok"
    assert row["title_zh"] == "风暴造成停电"
    assert row["body_zh"] == ""


def test_same_canonical_url_from_two_feeds_is_one_item(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    pages = {
        FEED_A: (200, rss(ARTICLE)),
        FEED_B: (200, rss(ARTICLE + "?utm_source=b")),
        ARTICLE: (200, article()),
    }
    net = FakeNet(pages, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1
    assert len(net.posts) == 2


def test_subscription_limits_are_sent_with_that_request(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    calls = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        calls.append((method, timeout, data))
        return net(method, url, timeout=timeout, headers=headers, data=data)

    use_model(config)
    execute(
        config,
        client=client,
        environ={},
        now="2026-11-09T01:00:00Z",
        targets=[
            {
                "model": "custom-model",
                "base_url": "https://models.example/v1",
                "api_key": "secret",
                "enabled": True,
                "timeout_seconds": 12,
                "max_tokens": 123,
                "temperature": 0.4,
                "retry_limit": 0,
            }
        ],
    )
    posts = [item for item in calls if item[0] == "POST"]
    assert len(posts) == 2
    assert posts[0][1] == 12
    body = json.loads(posts[0][2])
    assert body["model"] == "custom-model"
    assert body["max_tokens"] == 123
    assert body["temperature"] == 0.4
    assert json.loads(posts[1][2])["model"] == "custom-model"


def test_unknown_source_type_fails_only_that_feed(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True, kind="future"),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), FEED_B: (200, rss("https://example.com/other"))},
        envelope(MODEL),
    )
    code = execute(config, client=net, environ={}, now="2026-11-09T03:00:00Z")
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"][0]["id"] == "a"
    assert "还没有这个源类型" in snapshot["failed_feeds"][0]["error"]
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1


def test_poll_can_limit_itself_to_selected_feeds(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), FEED_B: (200, rss("https://example.com/other"))},
        envelope(MODEL),
    )
    code = execute(
        config,
        client=net,
        environ={},
        now="2026-11-09T03:00:00Z",
        only_feed_ids={"b"},
        task_id="daily",
        trigger="schedule",
    )
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"] == []
    conn = connect(config.database)
    items = conn.execute("SELECT feed_id FROM items ORDER BY feed_id").fetchall()
    assert [row["feed_id"] for row in items] == ["b"]
    run = conn.execute("SELECT task_id, trigger FROM poll_runs").fetchone()
    assert run["task_id"] == "daily"
    assert run["trigger"] == "schedule"
    logged = conn.execute("SELECT feed_id FROM poll_run_feeds").fetchall()
    assert [row["feed_id"] for row in logged] == ["b"]


def test_pause_leaves_the_remaining_feeds_for_the_next_run(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds, feed_concurrency=1)
    seen = {"stop": False}

    def progress(payload):
        if payload.get("step") == "已完成这个源":
            seen["stop"] = True

    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(MODEL),
    )
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T04:00:00Z",
        progress=progress,
        should_stop=lambda: seen["stop"],
    )
    assert code == 0
    assert FEED_B not in net.gets
    conn = connect(config.database)
    run = conn.execute("SELECT status FROM poll_runs").fetchone()
    logged = conn.execute(
        "SELECT feed_id, status FROM poll_run_feeds ORDER BY feed_id"
    ).fetchall()
    conn.close()
    assert run["status"] == "paused"
    assert [(row["feed_id"], row["status"]) for row in logged] == [("a", "ok")]


def test_pause_stops_before_the_next_item(tmp_path: Path):
    config = board_config(tmp_path)
    config = replace(
        config,
        feeds=(replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),),
        model_concurrency=1,
    )
    second = "https://example.com/next"
    body = (
        '<?xml version="1.0"?><rss><channel>'
        f"<item><title>Storm hits Texas</title><link>{ARTICLE}</link>"
        "<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>"
        f"<item><title>River rises</title><link>{second}</link>"
        "<pubDate>Mon, 09 Nov 2026 00:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>"
        "</channel></rss>"
    ).encode()
    seen = {"stop": False, "steps": []}

    def progress(payload):
        seen["steps"].append(payload.get("step"))
        if payload.get("step") == "解析" and payload.get("item_index") == 1:
            seen["stop"] = True

    net = FakeNet({FEED_A: (200, body), ARTICLE: (200, article())}, envelope(MODEL))
    use_model(config)
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T05:00:00Z",
        progress=progress,
        should_stop=lambda: seen["stop"],
    )
    assert code == 0
    assert ARTICLE not in net.gets
    assert second not in net.gets
    assert len(net.posts) == 1
    assert "拉取订阅" in seen["steps"]
    assert seen["steps"][-1] == "已暂停"
    conn = connect(config.database)
    run = conn.execute("SELECT status FROM poll_runs").fetchone()
    logged = conn.execute("SELECT status, item_count FROM poll_run_feeds").fetchone()
    conn.close()
    assert run["status"] == "paused"
    assert logged["status"] == "ok"
    assert logged["item_count"] == 2


def test_bad_config_and_held_lock_exit_before_work(tmp_path: Path):
    (tmp_path / "config.yaml").write_text("extra: 1\n", encoding="utf-8")
    assert main(["poll"], cwd=tmp_path, environ={}) == 2
    assert not (tmp_path / "board.sqlite").exists()

    text = (ROOT / "config.yaml").read_text(encoding="utf-8").replace("var/", "")
    (tmp_path / "config.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "poll.lock").write_text("held", encoding="utf-8")
    assert main(["poll"], cwd=tmp_path, environ={}) == 2


def _second_goal(config, prompts: dict | None = None):
    from news_board.store import create_goal, get_goal, init_db

    conn = connect(config.database)
    init_db(conn)
    default = get_goal(conn, "default")
    payload = {
        "id": "other",
        "name": "另一任务",
        "enabled": True,
        "feed_ids": [],
        "place_ids": [],
        "topic_ids": [],
        "translate_model": default["translate_model"],
        "translate_prompt": default["translate_prompt"],
        "brief_model": default["brief_model"],
        "brief_prompt": default["brief_prompt"],
        "score_model": default["score_model"],
        "score_prompt": default["score_prompt"],
    }
    if prompts:
        payload.update(prompts)
    create_goal(conn, payload)
    conn.close()


def test_blank_goal_prompts_use_the_supplied_factory_text(tmp_path: Path):
    from news_board.store import get_goal, init_db, update_goal

    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    conn = connect(config.database)
    init_db(conn)
    goal = get_goal(conn, "default")
    goal["translate_prompt"] = ""
    goal["brief_prompt"] = ""
    goal["score_prompt"] = ""
    update_goal(conn, goal)
    conn.close()
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    translate = (ROOT / "prompts" / "translate.md").read_text(encoding="utf-8").strip()
    score = (ROOT / "prompts" / "score.md").read_text(encoding="utf-8").strip()
    systems = [
        json.loads(raw)["messages"][0]["content"] for raw in net.posts
    ]
    sent = "\n".join(systems)
    assert translate in sent
    assert score in sent


def test_chosen_model_order_skips_a_failed_model(tmp_path: Path):
    from news_board.store import get_goal, init_db, update_goal

    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    conn = connect(config.database)
    init_db(conn)
    goal = get_goal(conn, "default")
    chain = ["Qwen/Qwen2.5-7B-Instruct", "gpt-4o-mini"]
    goal["translate_model"] = chain
    goal["brief_model"] = chain
    goal["score_model"] = chain
    update_goal(conn, goal)
    conn.close()
    use_model(config)
    seen = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if method == "GET":
            if url == FEED_A:
                return 200, rss(ARTICLE)
            return 200, article()
        seen.append(json.loads(data)["model"])
        if seen[-1] == "Qwen/Qwen2.5-7B-Instruct":
            return 500, b""
        return 200, envelope(MODEL)

    execute(
        config,
        client=client,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert seen == [
        "Qwen/Qwen2.5-7B-Instruct",
        "gpt-4o-mini",
        "Qwen/Qwen2.5-7B-Instruct",
        "deepseek-ai/DeepSeek-V4-Flash",
    ]
    conn = connect(config.database)
    model = conn.execute("SELECT model FROM goal_readings").fetchone()["model"]
    conn.close()
    assert model == "gpt-4o-mini"


def test_two_goals_fetch_one_feed_and_reuse_the_same_prompt(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    _second_goal(config)
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 0
    assert len(net.posts) == 3
    conn = connect(config.database)
    rows = conn.execute(
        "SELECT goal_id, status, score FROM goal_readings ORDER BY goal_id"
    ).fetchall()
    assert [(row["goal_id"], row["status"], row["score"]) for row in rows] == [
        ("default", "ok", 4),
        ("other", "ok", 4),
    ]
    shared = conn.execute("SELECT title_zh, score FROM analyses").fetchone()
    assert shared["title_zh"] == "风暴造成停电"
    assert shared["score"] is None


def test_different_goal_prompts_call_the_model_again_without_recrawling(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    _second_goal(
        config,
        {
            "translate_prompt": "另一套翻译",
            "brief_prompt": "另一套要点",
            "score_prompt": "另一套评分",
        },
    )
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 0
    assert len(net.posts) == 3


def test_two_tasks_share_one_translation_and_keep_their_own_scores(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    _second_goal(config, {"score_prompt": "另一套评分"})
    from news_board.store import get_goal, init_db, update_goal

    conn = connect(config.database)
    init_db(conn)
    for goal_id in ("default", "other"):
        goal = get_goal(conn, goal_id)
        goal["feed_ids"] = ["a"]
        update_goal(conn, goal)
    conn.close()
    use_model(config)

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if method == "GET":
            if url == FEED_B:
                raise AssertionError("unnamed feed was fetched")
            if url == FEED_A:
                return 200, rss(ARTICLE)
            return 200, article()
        system = json.loads(data)["messages"][0]["content"]
        payload = dict(MODEL)
        if "另一套评分" in system:
            payload["score"] = 1
        elif "字段有 schema" in system:
            payload["score"] = 5
        return 200, envelope(payload)

    execute(
        config,
        client=client,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    scores = {
        row["goal_id"]: row["score"]
        for row in conn.execute("SELECT goal_id, score FROM goal_readings")
    }
    shared = conn.execute("SELECT title_zh, score FROM analyses").fetchone()
    conn.close()
    assert scores == {"default": 5, "other": 1}
    assert shared["title_zh"] == "风暴造成停电"
    assert shared["score"] is None


def _feed(*entries: tuple[str, str, str], description: str | None = None) -> bytes:
    lede = (
        "Heavy rain and outages spread across the Texas grid tonight."
        if description is None
        else description
    )
    items = []
    for link, title, published in entries:
        date = f"<pubDate>{published}</pubDate>" if published else ""
        summary = f"<description>{lede}</description>" if lede else ""
        items.append(
            f"<item><title>{title}</title><link>{link}</link>{date}{summary}</item>"
        )
    body = "".join(items)
    return f'<?xml version="1.0"?><rss><channel>{body}</channel></rss>'.encode()


def test_model_off_writes_rule_tags_without_calling_the_model(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    page = _feed(
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 01:00:00 GMT")
    )
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert len(net.posts) == 1
    assert "字段有 schema".encode() not in net.posts[0]
    assert ARTICLE not in net.gets
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["goals"][0]["read_with_model"] is False
    from news_board.store import get_goal, topic_ids_for_goal

    conn = connect(tmp_path / "board.sqlite")
    goal = get_goal(conn, snapshot["goals"][0]["id"])
    assert goal["topic_ids"] == []
    assert snapshot["goals"][0]["topic_ids"] == topic_ids_for_goal(conn, goal)
    conn.close()
    item = snapshot["items"][0]
    reading = item["readings"]["default"]
    assert reading["status"] == "rule"
    assert reading["topic_source"] == "rule"
    assert reading["score"] is None
    assert reading["topics"] == [{"id": "outage", "name": "停电", "name_en": "Outage"}]
    assert "未读完" not in json.dumps(item, ensure_ascii=False)


def test_model_failure_keeps_the_rule_tag(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    page = _feed(
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 01:00:00 GMT")
    )
    net = FakeNet(
        {FEED_A: (200, page), "https://example.com/out": (200, article())},
        b"not-json",
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute(
        "SELECT status, topic_source, score FROM goal_readings"
    ).fetchone()
    tags = [item["topic_id"] for item in conn.execute("SELECT topic_id FROM goal_reading_topics")]
    conn.close()
    assert row["status"] == "failed"
    assert row["topic_source"] == "rule"
    assert row["score"] is None
    assert tags == ["outage"]
    assert "Power outage in Texas" in (tmp_path / "board.html").read_text(encoding="utf-8")


def test_each_feed_upgrades_only_three_dated_items_and_tags_go_first(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,), model_items_per_feed=2)
    page = _feed(
        ("https://example.com/market", "Markets wobble", "Mon, 09 Nov 2026 03:00:00 GMT"),
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 02:00:00 GMT"),
        ("https://example.com/war", "Airstrike near the port", "Mon, 09 Nov 2026 01:00:00 GMT"),
        ("https://example.com/old", "Power outage overnight", ""),
    )
    net = FakeNet(
        {
            FEED_A: (200, page),
            "https://example.com/out": (200, article()),
            "https://example.com/war": (200, article()),
        },
        envelope(MODEL),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    texts = [posted(raw) for raw in net.posts]
    score_posts = [text for text in texts if "字段有 schema" in text]
    scored = "\n".join(score_posts)
    assert len(score_posts) == 2
    assert "Power outage in Texas" in scored
    assert "Airstrike near the port" in scored
    assert "Markets wobble" not in scored
    assert "Power outage overnight" not in scored
    briefs = [text for text in texts if "导语" in text]
    assert len(briefs) == 4


def test_low_score_keeps_the_original_title(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    low = dict(MODEL)
    low["score"] = 2
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(low))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert len(net.posts) == 2
    conn = connect(config.database)
    score = conn.execute("SELECT score FROM goal_readings").fetchone()["score"]
    title = conn.execute("SELECT title_zh, body_zh FROM analyses").fetchone()
    conn.close()
    assert score == 2
    assert title["title_zh"] == "风暴造成停电"
    assert title["body_zh"] == ""
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert len(net.posts) == 2


def test_scored_item_missing_chinese_is_translated_without_rescoring(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 1
    conn = connect(config.database)
    item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
    from news_board import store

    store.save_goal_reading(
        conn,
        "default",
        item_id,
        {"status": "ok", "score": 1, "reason": "低"},
        "2026-11-09T01:30:00Z",
    )
    conn.close()
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 1
    assert "字段有 schema".encode() not in net.posts[0]
    conn = connect(config.database)
    score = conn.execute("SELECT score FROM goal_readings").fetchone()["score"]
    title = conn.execute("SELECT title_zh FROM analyses").fetchone()["title_zh"]
    conn.close()
    assert score == 1
    assert title == "风暴造成停电"
    execute(config, client=net, environ=env, now="2026-11-09T03:00:00Z")
    assert len(net.posts) == 1


def test_short_page_scores_without_a_brief(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    short = b"<html><body><article>Too short.</article></body></html>"
    page = rss(ARTICLE).replace(
        b"Heavy rain and outages spread across the Texas grid tonight.",
        b"Heavy rain and outages",
    )
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, short)}, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert ARTICLE not in net.gets
    assert all(b"Too short" not in item for item in net.posts)
    assert all("不要打 0".encode() not in item for item in net.posts)
    conn = connect(config.database)
    title = conn.execute("SELECT title_zh, summary_zh, brief_grade FROM analyses").fetchone()
    body = conn.execute("SELECT body_status, body_text FROM items").fetchone()
    reading = conn.execute("SELECT status, score FROM goal_readings").fetchone()
    conn.close()
    assert reading["status"] == "thin"
    assert reading["score"] is None
    assert title["title_zh"] == "风暴造成停电"
    assert title["summary_zh"] in (None, "")
    assert title["brief_grade"] in (None, "")
    assert body["body_status"] == "missing"
    assert body["body_text"] in (None, "")
    sent = len(net.posts)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert len(net.posts) == sent


def test_full_quota_does_not_refresh_an_old_missing_brief(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,), model_items_per_feed=1)
    old = "https://example.com/old-story"
    first = _feed(
        (old, "Power outage overnight", "Mon, 09 Nov 2026 01:00:00 GMT"),
    )
    net = FakeNet({FEED_A: (200, first)}, envelope(MODEL))
    execute(config, client=net, environ={}, now="2026-11-09T01:00:00Z")
    conn = connect(config.database)
    item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
    from news_board import store

    store.save_goal_reading(
        conn,
        "default",
        item_id,
        {"status": "ok", "score": 2, "reason": "旧"},
        "2026-11-09T01:30:00Z",
    )
    conn.close()
    fresh = "https://example.com/new-story"
    second = _feed(
        (fresh, "Power outage in Texas", "Mon, 09 Nov 2026 03:00:00 GMT"),
    )
    net.pages[FEED_A] = (200, second)
    net.pages[fresh] = (200, article())
    net.pages[old] = (200, article())
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert old not in net.gets
    assert fresh not in net.gets
    score_posts = [posted(raw) for raw in net.posts if "字段有 schema" in posted(raw)]
    assert len(score_posts) == 1
    assert len(net.posts) == 2
    conn = connect(config.database)
    rows = conn.execute(
        "SELECT source_url, title_zh FROM items LEFT JOIN analyses ON analyses.item_id = items.id"
    ).fetchall()
    conn.close()
    by_url = {row["source_url"]: row["title_zh"] for row in rows}
    assert by_url[fresh] == "风暴造成停电"
    assert by_url[old] in (None, "")


def test_a_real_lede_is_translated_and_labeled(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    page = f"""<?xml version="1.0"?>
<rss><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
</item></channel></rss>""".encode()
    short = b"<html><body><article>Too short.</article></body></html>"
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, short)}, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert len(net.posts) == 2
    written = net.posts[1].decode()
    assert lede in written
    assert "导语" in json.loads(written)["messages"][0]["content"]
    assert "要点速览" not in json.loads(written)["messages"][0]["content"]
    conn = connect(config.database)
    row = conn.execute("SELECT title_zh, summary_zh, brief_grade FROM analyses").fetchone()
    conn.close()
    assert row["title_zh"] == "风暴造成停电"
    assert row["summary_zh"] == "德克萨斯多地停电。"
    assert row["brief_grade"] == "lede"
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert len(net.posts) == 2


def test_feed_article_becomes_the_brief_without_opening_the_page(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = "South Africa is moving forward on plans to install 5.2 gigawatts."
    article_text = "The plant would supply the grid. " * 20
    page = f"""<?xml version="1.0"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
<content:encoded><![CDATA[<p>{article_text}</p>]]></content:encoded>
</item></channel></rss>""".encode()
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, article())}, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert ARTICLE not in net.gets
    assert len(net.posts) == 2
    assert b"supply the grid" in net.posts[0]
    assert "要点速览" in json.loads(net.posts[1].decode())["messages"][0]["content"]
    conn = connect(config.database)
    row = conn.execute("SELECT brief_grade FROM analyses").fetchone()
    body = conn.execute("SELECT body_status FROM items").fetchone()
    conn.close()
    assert row["brief_grade"] == "body"
    assert body["body_status"] == "ok"


def test_a_later_body_does_not_replace_the_lede(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    page = f"""<?xml version="1.0"?>
<rss><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
</item></channel></rss>""".encode()
    short = b"<html><body><article>Too short.</article></body></html>"
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, short)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 2
    net.pages[ARTICLE] = (200, article())
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 2
    assert ARTICLE not in net.gets
    conn = connect(config.database)
    score = conn.execute("SELECT score FROM goal_readings").fetchone()["score"]
    grade = conn.execute("SELECT brief_grade FROM analyses").fetchone()["brief_grade"]
    conn.close()
    assert score == 4
    assert grade == "lede"
    execute(config, client=net, environ=env, now="2026-11-09T03:00:00Z")
    assert len(net.posts) == 2


def test_a_later_feed_body_does_not_rewrite_the_stored_item(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    article_text = "The plant would supply the grid. " * 20
    first = f"""<?xml version="1.0"?>
<rss><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
</item></channel></rss>""".encode()
    second = f"""<?xml version="1.0"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
<content:encoded><![CDATA[<p>{article_text}</p>]]></content:encoded>
</item></channel></rss>""".encode()
    net = FakeNet({FEED_A: (200, first)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 2
    net.pages[FEED_A] = (200, second)
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 2
    conn = connect(config.database)
    row = conn.execute(
        "SELECT title_zh, brief_grade, body_text FROM analyses JOIN items ON items.id = analyses.item_id"
    ).fetchone()
    conn.close()
    assert row["title_zh"] == "风暴造成停电"
    assert row["brief_grade"] == "lede"
    assert "supply the grid" not in (row["body_text"] or "")
    execute(config, client=net, environ=env, now="2026-11-09T03:00:00Z")
    assert len(net.posts) == 2


def test_an_existing_body_is_not_upgraded_just_because_the_title_exists(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = (
        "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    )
    page = f"""<?xml version="1.0"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item>
<title>Nuclear plan</title>
<link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{lede}</description>
<content:encoded><![CDATA[<p>{"The plant would supply the grid. " * 20}</p>]]></content:encoded>
</item></channel></rss>""".encode()
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    conn = connect(config.database)
    conn.execute(
        """
        UPDATE analyses
        SET brief_grade = '', summary_zh = '', summary_en = '', text_state = 'title'
        """
    )
    conn.commit()
    conn.close()
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 2
    conn = connect(config.database)
    row = conn.execute("SELECT title_zh, brief_grade, text_state FROM analyses").fetchone()
    conn.close()
    assert row["title_zh"] == "风暴造成停电"
    assert row["brief_grade"] in (None, "")
    assert row["text_state"] == "title"


def test_drain_finishes_stored_items_without_fetching_again(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,), model_items_per_feed=1, model_concurrency=1)
    second = "https://example.com/next"
    body = (
        '<?xml version="1.0"?><rss><channel>'
        f"<item><title>Storm hits Texas</title><link>{ARTICLE}</link>"
        "<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>"
        f"<item><title>River rises</title><link>{second}</link>"
        "<pubDate>Mon, 09 Nov 2026 00:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>"
        "</channel></rss>"
    ).encode()
    net = FakeNet({FEED_A: (200, body)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert net.gets.count(FEED_A) == 1
    assert len(net.posts) == 3
    assert poll._drain(config, net, env, None) == 0
    assert net.gets.count(FEED_A) == 1
    assert second not in net.gets
    assert len(net.posts) == 4
    conn = connect(config.database)
    scores = conn.execute(
        "SELECT COUNT(*) FROM goal_readings WHERE status = 'ok' AND typeof(score) = 'integer'"
    ).fetchone()[0]
    conn.close()
    assert scores == 2


def test_a_partial_page_is_not_opened_on_the_next_poll(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    lede = "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
    page = (
        '<?xml version="1.0"?><rss><channel><item>'
        f"<title>Nuclear plan</title><link>{ARTICLE}</link>"
        "<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>"
        f"<description>{lede}</description>"
        "</item></channel></rss>"
    ).encode()
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, article())}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert ARTICLE not in net.gets
    conn = connect(config.database)
    conn.execute("UPDATE items SET body_status = 'partial'")
    conn.commit()
    conn.close()
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert ARTICLE not in net.gets
    assert len(net.posts) == 2


LEDE = (
    "South Africa is moving forward on plans to install 5.2 gigawatts of nuclear capacity."
)


def _rss(link: str, title: str, description: str) -> bytes:
    return f"""<?xml version="1.0"?>
<rss><channel><item>
<title>{title}</title>
<link>{link}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>{description}</description>
</item></channel></rss>""".encode()


def _one(tmp_path: Path, link: str, title: str, description: str):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    page = _rss(link, title, description)
    return config, page


def test_scoring_off_still_writes_the_title(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Storm hits Texas", "Heavy rain and outages")
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert len(net.posts) == 1
    assert "字段有 schema".encode() not in net.posts[0]
    conn = connect(config.database)
    title = conn.execute("SELECT title_zh, summary_zh FROM analyses").fetchone()
    score = conn.execute("SELECT score FROM goal_readings").fetchone()["score"]
    conn.close()
    assert title["title_zh"] == "风暴造成停电"
    assert title["summary_zh"] in (None, "")
    assert score is None


def test_old_canonical_url_stays_outside_the_text_cohort(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Storm hits Texas", "Heavy rain and outages")
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    execute(config, client=net, environ={}, now="2026-11-09T01:00:00Z")
    conn = connect(config.database)
    conn.execute("UPDATE items SET text_cohort = 0")
    conn.commit()
    conn.close()
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert net.posts == []
    conn = connect(config.database)
    cohort = conn.execute("SELECT text_cohort FROM items").fetchone()["text_cohort"]
    conn.close()
    assert cohort == 0


def test_title_only_when_no_goal_wants_a_brief(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Nuclear plan", LEDE)
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert "导语" not in posted(net.posts[0])
    conn = connect(config.database)
    row = conn.execute("SELECT summary_zh, brief_grade FROM analyses").fetchone()
    conn.close()
    assert row["summary_zh"] in (None, "")
    assert row["brief_grade"] in (None, "")


def test_one_covering_goal_writes_the_brief_once(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Nuclear plan", LEDE)
    conn = connect(config.database)
    from news_board.store import init_db

    init_db(conn)
    conn.execute("UPDATE goals SET wants_brief = 1 WHERE id = 'default'")
    conn.commit()
    conn.close()
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 1
    assert "导语" in posted(net.posts[0])
    conn = connect(config.database)
    from news_board.store import create_goal, get_goal

    default = get_goal(conn, "default")
    create_goal(
        conn,
        {
            "id": "other",
            "name": "另一任务",
            "enabled": True,
            "feed_ids": [],
            "place_ids": [],
            "topic_ids": [],
            "wants_brief": True,
            "read_with_model": False,
            "score_prompt": default["score_prompt"],
        },
    )
    conn.close()
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 1
    conn = connect(config.database)
    row = conn.execute("SELECT summary_zh, brief_grade FROM analyses").fetchone()
    conn.close()
    assert row["summary_zh"] == "德克萨斯多地停电。"
    assert row["brief_grade"] == "lede"


def test_another_goal_can_still_request_the_brief(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Nuclear plan", LEDE)
    conn = connect(config.database)
    from news_board.store import init_db

    init_db(conn)
    conn.execute("UPDATE goals SET wants_brief = 0 WHERE id = 'default'")
    conn.commit()
    conn.close()
    _second_goal(config, {"wants_brief": True, "read_with_model": False})
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute("SELECT summary_zh, brief_grade FROM analyses").fetchone()
    conn.close()
    assert row["summary_zh"] == "德克萨斯多地停电。"
    assert row["brief_grade"] == "lede"


def test_score_stays_when_scoring_is_turned_off(tmp_path: Path):
    config, page = _one(
        tmp_path,
        ARTICLE,
        "Power outage in Texas",
        "Heavy rain and outages spread across the Texas grid tonight.",
    )
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    conn = connect(config.database)
    row = conn.execute(
        "SELECT score, reason, topic_source FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    topics = [
        item["topic_id"]
        for item in conn.execute(
            "SELECT topic_id FROM goal_reading_topics WHERE goal_id = 'default'"
        )
    ]
    assert row["score"] == 4
    assert row["reason"] == "停电"
    assert row["topic_source"] == "model"
    assert "outage" in topics
    conn.execute("UPDATE goals SET read_with_model = 0")
    conn.commit()
    conn.close()
    fresh = "https://example.com/next"
    net.pages[FEED_A] = (
        200,
        _rss(
            fresh,
            "Markets wobble",
            "Heavy rain and outages spread across the Texas grid tonight.",
        ),
    )
    before = len(net.posts)
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == before + 1
    assert "字段有 schema".encode() not in net.posts[-1]
    conn = connect(config.database)
    kept = conn.execute(
        "SELECT score FROM goal_readings WHERE goal_id = 'default' AND item_id = 1"
    ).fetchone()["score"]
    fresh_score = conn.execute(
        """
        SELECT goal_readings.score FROM goal_readings
        JOIN items ON items.id = goal_readings.item_id
        WHERE items.canonical_url = ?
        """,
        (fresh,),
    ).fetchone()["score"]
    conn.close()
    assert kept == 4
    assert fresh_score is None


def test_unusable_title_stops_but_a_missing_key_does_not(tmp_path: Path):
    config, page = _one(tmp_path, ARTICLE, "Storm hits Texas", "Heavy rain and outages")
    net = FakeNet({FEED_A: (200, page)}, b"not-json")
    execute(config, client=net, environ={}, now="2026-11-09T01:00:00Z")
    conn = connect(config.database)
    state = conn.execute("SELECT text_state FROM analyses").fetchone()
    conn.close()
    assert (state["text_state"] or "") == ""
    assert net.posts == []
    fresh = "https://example.com/next"
    net.pages[FEED_A] = (200, _rss(fresh, "Storm hits Texas", "Heavy rain and outages"))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T02:00:00Z",
    )
    assert len(net.posts) >= 1
    conn = connect(config.database)
    rows = {
        row["canonical_url"]: row["text_state"]
        for row in conn.execute(
            "SELECT items.canonical_url, analyses.text_state FROM items LEFT JOIN analyses ON analyses.item_id = items.id"
        )
    }
    conn.close()
    assert (rows[ARTICLE] or "") == ""
    assert rows[fresh] == "stopped"
    failed = len(net.posts)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T03:00:00Z",
    )
    assert len(net.posts) == failed


def test_budget_stop_does_not_mark_shared_text_stopped(tmp_path: Path):
    config, page = _one(
        tmp_path,
        ARTICLE,
        "Storm hits Texas",
        "Heavy rain and outages spread across the Texas grid tonight.",
    )
    config = replace(config, max_model_calls_per_run=1)
    net = FakeNet({FEED_A: (200, page)}, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert len(net.posts) == 1
    assert "字段有 schema" in posted(net.posts[0])
    conn = connect(config.database)
    state = conn.execute("SELECT text_state FROM analyses").fetchone()["text_state"]
    conn.close()
    assert (state or "") != "stopped"


def test_a_later_round_leaves_the_old_row_and_scores_only_the_new_one(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(
        config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True, open_page=True
    )
    config = replace(config, feeds=(feed,), model_items_per_feed=3)
    old = "https://example.com/old-failed"
    fresh = "https://example.com/new-story"
    conn = connect(config.database)
    from news_board.store import init_db, save_body, save_rule_reading, sync_feeds, upsert_item

    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "a", "name": "源A", "url": FEED_A, "enabled": True, "kind": "rss", "open_page": True}],
    )
    old_id = upsert_item(
        conn,
        {
            "canonical_url": old,
            "source_url": old,
            "feed_id": "a",
            "title": "Old outage",
            "summary": "The first account.",
            "published_at": "2026-11-09T03:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    save_body(conn, old_id, "request_failed", "", "2026-11-09T01:00:00Z", "")
    conn.execute(
        "UPDATE items SET updated_at = ? WHERE id = ?",
        ("2026-11-09T01:00:00Z", old_id),
    )
    save_rule_reading(conn, "default", old_id, [], "2026-11-09T01:00:00Z")
    conn.commit()
    conn.close()
    page = f"""<?xml version="1.0"?>
<rss><channel>
<item><title>Rewritten old outage</title><link>{old}</link>
<pubDate>Mon, 09 Nov 2026 03:00:00 GMT</pubDate>
<description>A rewritten summary that must not land.</description></item>
<item><title>New storm hits Texas</title><link>{fresh}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>
</channel></rss>""".encode()
    net = FakeNet(
        {FEED_A: (200, page), fresh: (200, article()), old: (200, article())},
        envelope(MODEL),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T04:00:00Z",
    )
    assert old not in net.gets
    assert fresh in net.gets
    conn = connect(config.database)
    kept = conn.execute(
        "SELECT title, summary, source_url, body_status, updated_at FROM items WHERE id = ?",
        (old_id,),
    ).fetchone()
    reading = conn.execute(
        "SELECT status, score, analyzed_at FROM goal_readings WHERE item_id = ?",
        (old_id,),
    ).fetchone()
    new_score = conn.execute(
        """
        SELECT goal_readings.score
        FROM goal_readings JOIN items ON items.id = goal_readings.item_id
        WHERE items.canonical_url = ?
        """,
        (fresh,),
    ).fetchone()
    scores = conn.execute(
        """
        SELECT items.canonical_url
        FROM goal_readings JOIN items ON items.id = goal_readings.item_id
        WHERE goal_readings.status = 'ok' AND typeof(goal_readings.score) = 'integer'
        """
    ).fetchall()
    conn.close()
    assert kept["title"] == "Old outage"
    assert kept["summary"] == "The first account."
    assert kept["source_url"] == old
    assert kept["body_status"] == "request_failed"
    assert kept["updated_at"] == "2026-11-09T01:00:00Z"
    assert reading["analyzed_at"] == "2026-11-09T01:00:00Z"
    assert reading["score"] is None
    assert new_score["score"] == 4
    assert [row["canonical_url"] for row in scores] == [fresh]
