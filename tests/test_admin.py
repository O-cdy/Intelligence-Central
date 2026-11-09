import json
import shutil
from pathlib import Path

import pytest

from news_board.admin import AdminApp
from news_board.analyze import compose_prompt
from news_board.discover import inspect_bytes
from news_board.feeds import parse_rss, propose_feed_id
from news_board.overlay import OverlayError, add_feed, disable_feed, public_endpoints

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
        }
    )
    app.save_model(
        {
            "name": "乙",
            "base_url": "https://b.example/v1",
            "models": ["model-b"],
            "api_key": "key-b-secret",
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
    shown = app.reveal_model({"id": by_name["甲"]["id"]})
    assert shown["api_key"] == "key-a-secret"
    other = app.reveal_model({"id": by_name["乙"]["id"]})
    assert other["api_key"] == "key-b-secret"
    monkeypatch.setenv("NEWSBOARD_NEWAPI_API_KEY", "env-key-for-test")
    assert "env-key-for-test" not in json.dumps(app.state(), ensure_ascii=False)
    with pytest.raises(OverlayError):
        app.reveal_model({"id": "default"})


def test_admin_page_has_poll_button_and_no_external_script():
    page = (ROOT / "templates" / "admin.html").read_text(encoding="utf-8")
    assert "立即抓取" in page
    assert "添加订阅" in page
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
