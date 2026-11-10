import json
import shutil
from pathlib import Path

import pytest

from news_board.admin import AdminApp
from news_board.analyze import compose_prompt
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
from news_board.sources import UnknownSource, get_source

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
    for name in ("translate.md", "brief.md", "score.md", "analyze.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)

    def client(method, url, *, timeout, headers, data=None):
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
    shown = app.reveal_model({"id": by_name["甲"]["id"]})
    assert shown["api_key"] == "key-a-secret"
    other = app.reveal_model({"id": by_name["乙"]["id"]})
    assert other["api_key"] == "key-b-secret"
    monkeypatch.setenv("NEWSBOARD_NEWAPI_API_KEY", "env-key-for-test")
    assert "env-key-for-test" not in json.dumps(app.state(), ensure_ascii=False)
    with pytest.raises(OverlayError):
        app.reveal_model({"id": "default"})


def test_list_models_uses_the_typed_or_saved_key(tmp_path: Path):
    root = tmp_path
    (root / "templates").mkdir()
    (root / "prompts").mkdir()
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    seen = {}

    def client(method, url, *, timeout, headers, data=None):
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
    for name in ("translate.md", "brief.md", "score.md", "analyze.md"):
        shutil.copy(ROOT / "prompts" / name, root / "prompts" / name)

    def client(method, url, *, timeout, headers, data=None):
        assert method == "GET"
        if url.endswith("/desk"):
            return 200, PAGE
        if "down" in url:
            return 503, b""
        return 200, ATOM

    app = AdminApp(root, client=client)
    assert app.state()["source_types"] == [{"kind": "rss", "label": "RSS / Atom"}]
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


def test_admin_page_has_poll_button_and_no_external_script():
    page = (ROOT / "templates" / "admin.html").read_text(encoding="utf-8")
    assert "立即抓取" in page
    assert "新建" in page
    assert "测试连接" in page
    assert "获取可用模型" in page
    assert "超时秒数" in page
    assert "保存参数" not in page
    assert "添加订阅" not in page
    assert "共用密钥" not in page
    assert "尝试顺序" not in page
    assert "确认删除" in page
    assert "确认停用" in page
    assert "重新启用" in page
    assert 'id="save-new"' not in page
    assert "src=" not in page
    text = compose_prompt({"translate": "译", "brief": "要点", "score": "评分"})
    assert "{title}" in text and "{content}" in text
    assert "country_code" in text
