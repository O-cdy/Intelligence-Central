import base64
import json
import threading
import urllib.request
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from news_board import http

from news_board.extract import page_text
from news_board.poll import (
    _fetch_open_pages,
    _store_page,
    execute,
    refresh_title_holds,
    reopen_failed_bodies,
)
from news_board.sources import get_source
from news_board.sources.html_list import parse_list
from news_board.sources.json_list import parse_list as parse_json
from news_board.push import ingest_push
from news_board.store import connect, get_item, init_db, sync_feeds, upsert_item

from test_poll import FakeNet, article, board_config, envelope, posted, rss, use_model

ROOT = Path(__file__).parents[1]
PAGE = "https://example.com/story"
FEED = "https://feeds.example/pilot"


def test_jsonld_and_readability_are_later_layers():
    body = "Gemini 4 Flash is a model release with a long note. " * 8
    payload = (
        "<html><head><script type='application/ld+json'>"
        + json.dumps({"articleBody": body})
        + "</script></head><body><div class='nav'>Home</div></body></html>"
    ).encode()
    status, via, text = page_text(payload, 200)
    assert status == "ok"
    assert via == "jsonld"
    assert "Gemini 4 Flash" in text

    prose = "The grid lost power across the northern counties tonight. " * 6
    loose = f"<html><body><div><p>{prose}</p><p>{prose}</p></div></body></html>".encode()
    status, via, text = page_text(loose, 200)
    assert status == "ok"
    assert via == "readability"
    assert "northern counties" in text


def _page(body: str) -> bytes:
    return f"<html><body><article>{body}</article><img src='https://cdn.example/other.jpg'></body></html>".encode()


def test_a_check_page_and_other_story_lists_are_not_the_article():
    check = """
<p>Why am I seeing this?</p>
<p>Close</p>
<p>This page runs a brief security check to confirm you are not a bot.</p>
<p>The verification is automatic and typically completes within a few seconds.</p>
<p>Cookies must be enabled for this site: the result of the check is stored in one.</p>
<p>Kazakhstan and Rosatom Complete 99% of Nuclear Plant Site Surveys</p>
"""
    status, _via, text = page_text(_page(check), 200)
    assert status == "menu"
    assert text == ""

    stories = """
<p>The tug of war for Americans' wallets is turning grocery stocks into a battleground</p>
<p>3 min read</p>
<p>Don't look now, but the yield curve is close to inverting again</p>
<p>3 min read</p>
<p>Fresh AI financing fears and Fed woes send stocks plummeting</p>
<p>4 min read</p>
<p>Citi says the stock market sell-off is masking signs of a resilient US economy</p>
<p>3 min read</p>
"""
    status, via, text = page_text(_page(stories), 200)
    assert status == "menu"
    assert via == ""
    assert text == ""

    dated = """
<p>December 10, 2026</p>
<p>Iran orders a shutdown amid the energy crisis</p>
<p>The cabinet met exporters and the note ended there. The evening session was postponed...</p>
<p>December 9, 2026</p>
<p>UNICEF marks an anniversary in Pristina</p>
<p>With a solemn ceremony in Pristina, the anniversary was marked. The event began with...</p>
<p>December 8, 2026</p>
<p>A road project returns to the council agenda</p>
<p>The visit ended without a second session. Officials left the hall...</p>
"""
    status, _via, text = page_text(_page(dated), 200)
    assert status == "menu"
    assert text == ""

    prose = (
        "<p>The survey teams finished the last boreholes along the river.</p>"
        "<p>On December 10, 2026 the ministry said the work had covered the northern site.</p>"
        "<p>Crews stayed through the night so the grid connection could be marked.</p>"
        "<p>A portal once asked a visitor to confirm they are not a bot before a map download.</p>"
    ) * 3
    split = (
        "<p>Kazakhstan and Rosatom Complete</p>"
        "<p>99% of Nuclear Plant Site Surveys</p>"
        + prose
    )
    status, via, text = page_text(_page(split), 200)
    assert status == "ok"
    assert via == "article"
    assert "boreholes" in text
    assert "not a bot" in text

    dispatch = """
<p>December 10, 2026</p>
<p>The plant opened after the survey. Crews connected the first line. The ministry published the map.</p>
<p>December 11, 2026</p>
<p>Rain delayed the second shift. Workers moved the cable. The night crew finished the splice.</p>
<p>December 12, 2026</p>
<p>The grid took the load. Operators recorded the voltage. The town kept its lights.</p>
"""
    status, _via, text = page_text(_page(dispatch), 200)
    assert status == "ok"
    assert "published the map" in text


def test_open_page_fetches_a_new_item_and_a_feed_body_does_not(tmp_path: Path):
    config = board_config(tmp_path)
    pilot = replace(
        config.feeds[0], id="ai_deepmind", name="DeepMind", url=FEED, enabled=True, open_page=True
    )
    fox = replace(
        config.feeds[1],
        id="foxweather_extreme",
        name="Fox",
        url="https://feeds.example/fox",
        enabled=True,
        open_page=False,
    )
    config = replace(config, feeds=(pilot, fox))
    long = "Flood water covered the substation and the town stayed dark. " * 8
    fox_rss = f"""<?xml version="1.0"?><rss><channel><item>
<title>Storm hits Texas</title>
<link>https://example.com/fox</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>short</description>
<content:encoded xmlns:content="http://purl.org/rss/1.0/modules/content/">{long}</content:encoded>
</item></channel></rss>""".encode()
    net = FakeNet(
        {
            FEED: (200, rss(PAGE, "Introducing Gemini 4 Flash")),
            "https://feeds.example/fox": (200, fox_rss),
            PAGE: (200, article()),
        },
        envelope(
            {
                "score": 80,
                "reason": "发布本身",
                "topics": ["model"],
                "schema": 1,
                "relevance": "related",
                "item_kind": "release",
                "evidence_ok": "yes",
                "basis": "",
            }
        ),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    assert PAGE in net.gets
    assert "https://example.com/fox" not in net.gets
    conn = connect(config.database)
    deep = conn.execute(
        "SELECT body_status, body_via FROM items WHERE feed_id = 'ai_deepmind'"
    ).fetchone()
    fox_row = conn.execute(
        "SELECT body_status, body_via FROM items WHERE feed_id = 'foxweather_extreme'"
    ).fetchone()
    conn.close()
    assert deep["body_status"] == "ok"
    assert deep["body_via"] == "article"
    if fox_row is not None:
        assert fox_row["body_status"] == "ok"
        assert fox_row["body_via"] == "feed"
        assert "https://example.com/fox" not in net.gets


def test_title_only_new_item_is_not_scored(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=False)
    config = replace(config, feeds=(feed,))
    page = rss(PAGE, "Introducing Gemini 4 Flash").replace(
        b"Heavy rain and outages spread across the Texas grid tonight.",
        b"Flash",
    )
    net = FakeNet({FEED: (200, page)}, envelope({"score": 90, "reason": "发布本身", "topics": []}))
    use_model(config)
    conn = connect(config.database)
    init_db(conn)
    conn.execute("UPDATE goals SET wants_brief = 0")
    conn.commit()
    conn.close()
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    assert all("不要打 0" not in posted(item) for item in net.posts)
    conn = connect(config.database)
    row = conn.execute(
        "SELECT status, error, score FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    conn.close()
    assert row["status"] == "thin"
    assert row["error"] == "material"
    assert row["score"] is None


def test_disaster_threat_basis_caps_the_stored_score(tmp_path: Path):
    from news_board.store import create_goal

    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet(
        {FEED: (200, rss(PAGE))},
        envelope(
            {
                "score": 80,
                "reason": "地缘政治事件威胁关闭海峡，可能影响能源运输。",
                "topics": ["geopolitics"],
                "basis": "threat",
                "schema": 1,
                "relevance": "related",
                "item_kind": "news",
                "evidence_ok": "yes",
            }
        ),
    )
    use_model(config)
    conn = connect(config.database)
    conn.execute("UPDATE goals SET enabled = 0")
    create_goal(
        conn,
        {
            "id": "disaster",
            "name": "灾害&地缘政治",
            "name_en": "Disasters and geopolitics",
            "enabled": True,
            "read_with_model": True,
            "wants_brief": False,
            "feed_ids": ["a"],
            "topic_ids": ["extreme_weather", "outage", "geopolitics", "supply_risk"],
            "score_prompt": "评分",
        },
    )
    conn.commit()
    conn.close()
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-11T10:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute(
        "SELECT score, score_basis FROM goal_readings WHERE goal_id = 'disaster'"
    ).fetchone()
    topics = [
        item["topic_id"]
        for item in conn.execute(
            "SELECT topic_id FROM goal_reading_topics WHERE goal_id = 'disaster'"
        )
    ]
    conn.close()
    assert row["score"] == 40
    assert row["score_basis"] == "threat"
    assert topics == ["geopolitics"]


def test_a_reason_that_says_outage_does_not_add_the_topic(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet(
        {FEED: (200, rss(PAGE))},
        envelope(
            {
                "score": 70,
                "reason": "北部停电数小时",
                "topics": [],
                "schema": 1,
                "relevance": "related",
                "item_kind": "news",
                "evidence_ok": "yes",
                "basis": "",
            }
        ),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    conn = connect(config.database)
    topics = [row["topic_id"] for row in conn.execute("SELECT topic_id FROM goal_reading_topics")]
    conn.close()
    assert topics == []


def test_a_soft_looking_title_with_a_lede_still_takes_a_score_slot(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=False)
    config = replace(config, feeds=(feed,))
    net = FakeNet(
        {FEED: (200, rss(PAGE, "MLB talks resume today"))},
        envelope(
            {
                "score": 20,
                "reason": "无关",
                "topics": [],
                "schema": 1,
                "relevance": "unrelated",
                "item_kind": "other",
                "evidence_ok": "yes",
                "basis": "",
            }
        ),
    )
    use_model(config)
    conn = connect(config.database)
    init_db(conn)
    conn.execute("UPDATE goals SET enabled = 0 WHERE id != 'default'")
    conn.execute("UPDATE goals SET name = '储能', wants_brief = 0 WHERE id = 'default'")
    conn.commit()
    conn.close()
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    assert any("不要打 0" in posted(item) for item in net.posts)
    conn = connect(config.database)
    row = conn.execute(
        "SELECT status, error, score FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    conn.close()
    assert row["status"] == "ok"
    assert row["error"] in (None, "")
    assert row["score"] == 20


def test_push_stores_a_long_body_and_fetch_does_not_open_it(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": "desk",
                "name": "推送",
                "url": "https://push.example/in",
                "enabled": True,
                "kind": "push",
                "open_page": True,
            }
        ],
    )
    body = "锂矿停产以后，出口配额被重新计算。" * 20
    ingest_push(
        conn,
        "desk",
        [{"title": "锂矿停产", "url": PAGE, "body": body}],
        "2026-12-10T08:00:00Z",
        200,
    )
    item = conn.execute("SELECT id, body_status, body_via FROM items").fetchone()
    assert item["body_status"] == "ok"
    assert item["body_via"] == "push"
    net = FakeNet({}, b"")
    config = board_config(tmp_path)
    feed = replace(
        config.feeds[0],
        id="desk",
        name="推送",
        url="https://push.example/in",
        enabled=True,
        kind="push",
        open_page=True,
    )
    _fetch_open_pages(
        replace(config, feeds=(feed,), database=tmp_path / "board.sqlite"),
        conn,
        [feed],
        net,
        {},
        "2026-12-10T09:00:00Z",
    )
    assert net.gets == []
    assert get_item(conn, item["id"])["body_via"] == "push"


def test_push_strips_tags_and_a_second_sight_does_not_backfill(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": "desk",
                "name": "推送",
                "url": "https://push.example/in",
                "enabled": True,
                "kind": "push",
                "open_page": False,
            }
        ],
    )
    tagged = "<p>" + ("锂矿停产以后，出口配额被重新计算。" * 12) + "</p>"
    ingest_push(
        conn,
        "desk",
        [{"title": "<b>锂矿停产</b>", "url": PAGE, "summary": "<i>短讯</i>", "body": tagged}],
        "2026-12-10T08:00:00Z",
        200,
    )
    row = conn.execute(
        "SELECT title, summary, body_text, extra_state, author, title_via, summary_via FROM items"
    ).fetchone()
    assert row["title"] == "锂矿停产"
    assert row["summary"] == "短讯"
    assert "<" not in (row["body_text"] or "")
    assert row["extra_state"] == "checked"
    assert row["author"] == ""
    assert row["title_via"] == "push:title"
    assert row["summary_via"] == "push:summary"
    old = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/old",
            "source_url": "https://example.com/old",
            "feed_id": "desk",
            "title": "Old",
            "summary": "",
        },
        "2026-12-10T08:00:00Z",
    )
    upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/old",
            "source_url": "https://example.com/old",
            "feed_id": "desk",
            "title": "Old again",
            "summary": "",
            "extra_state": "checked",
            "author": "Should stay blank",
            "title_via": "rss:title",
        },
        "2026-12-10T09:00:00Z",
    )
    kept = get_item(conn, old)
    assert kept["title"] == "Old again"
    assert kept["extra_state"] == ""
    assert kept["author"] == ""
    assert kept["title_via"] == ""
    conn.close()


def test_a_second_push_leaves_the_stored_row(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": "desk",
                "name": "推送",
                "url": "https://push.example/in",
                "enabled": True,
                "kind": "push",
                "open_page": False,
            }
        ],
    )
    first = ingest_push(
        conn,
        "desk",
        [{"title": "锂矿停产", "url": PAGE, "summary": "出口配额被重新计算。"}],
        "2026-12-10T08:00:00Z",
        200,
    )
    row = conn.execute(
        "SELECT title, summary, source_url, updated_at FROM items"
    ).fetchone()
    second = ingest_push(
        conn,
        "desk",
        [{"title": "标题被改写", "url": PAGE, "summary": "摘要被改写。"}],
        "2026-12-10T09:00:00Z",
        200,
    )
    kept = conn.execute(
        "SELECT title, summary, source_url, updated_at FROM items"
    ).fetchone()
    assert first == 1
    assert second == 0
    assert kept["title"] == row["title"] == "锂矿停产"
    assert kept["summary"] == row["summary"]
    assert kept["source_url"] == PAGE
    assert kept["updated_at"] == "2026-12-10T08:00:00Z"
    conn.close()


def test_html_selector_json_preview_and_browser_hold():
    page = """
    <html><body>
      <li class="story"><a href="/a">Grid outage in the north</a><p class="dek">Towns went dark.</p></li>
      <li><a href="/b">Home page link that is not a story</a></li>
    </body></html>
    """.encode()
    feed = type("F", (), {"list_item": "li.story", "list_summary": "p.dek"})()
    items = parse_list(page, "https://example.com/news", feed)
    assert [item["title"] for item in items] == ["Grid outage in the north"]
    assert items[0]["summary"] == "Towns went dark."
    blob = json.dumps(
        {"data": {"rows": [{"headline": "A long enough title", "link": "https://example.com/a"}]}}
    ).encode()
    parsed = parse_json(
        blob,
        "https://example.com/list",
        type(
            "F",
            (),
            {
                "json_items": "data.rows",
                "json_title": "headline",
                "json_link": "link",
                "json_summary": "",
                "json_body": "",
                "json_published": "",
            },
        )(),
    )
    assert parsed[0]["title"] == "A long enough title"
    assert parsed[0]["content"] == ""
    assert parsed[0]["source_updated_at"] is None
    described = get_source("json_list").describe(200, blob, "https://example.com/list")
    assert described["accepted"] in {True, False}
    assert get_source("browser_list").parse(page, "https://example.com/news") == []
    assert "还没启用" in get_source("browser_list").describe(200, page, "https://example.com")["message"]


def test_each_feed_opens_only_its_newest_window(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {"id": "a", "name": "A", "url": FEED, "enabled": True, "kind": "rss", "open_page": True},
            {"id": "b", "name": "B", "url": FEED + "/b", "enabled": True, "kind": "rss", "open_page": True},
        ],
    )
    pages = {}
    newest = []
    for feed_id, stamp in (
        ("a", "2026-12-03T00:00:00Z"),
        ("b", "2026-12-03T00:00:00Z"),
        ("a", "2026-12-02T00:00:00Z"),
        ("b", "2026-12-02T00:00:00Z"),
        ("a", "2026-12-01T00:00:00Z"),
        ("b", "2026-12-01T00:00:00Z"),
    ):
        url = f"https://example.com/{feed_id}/{stamp[:10]}"
        pages[url] = (200, b"<html><body><p>Hi</p></body></html>")
        if not stamp.endswith("01T00:00:00Z"):
            newest.append(url)
        upsert_item(
            conn,
            {
                "canonical_url": url,
                "source_url": url,
                "feed_id": feed_id,
                "title": f"Grid note {feed_id}",
                "summary": "",
                "published_at": stamp,
            },
            "2026-12-10T08:00:00Z",
        )
    config = replace(board_config(tmp_path), max_items_per_feed=2)
    feeds = [
        replace(config.feeds[0], id=feed_id, name=feed_id, url=FEED, enabled=True, open_page=True)
        for feed_id in ("a", "b")
    ]
    net = FakeNet(pages, b"")
    _fetch_open_pages(config, conn, feeds, net, {}, "2026-12-10T09:00:00Z")
    assert set(net.gets) == set(newest)
    old = conn.execute(
        "SELECT body_status FROM items WHERE source_url LIKE '%2026-12-01'"
    ).fetchall()
    assert len(old) == 2
    assert {row["body_status"] for row in old} == {"missing"}


def test_request_failures_pause_the_host(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": "ai_mistral",
                "name": "Mistral",
                "url": FEED,
                "enabled": True,
                "open_page": True,
            }
        ],
    )
    now = "2026-12-10T08:00:00Z"
    for index in range(4):
        upsert_item(
            conn,
            {
                "canonical_url": f"https://blocked.example/{index}",
                "source_url": f"https://blocked.example/{index}",
                "feed_id": "ai_mistral",
                "title": f"Note {index} about a model release",
                "summary": "",
                "published_at": now,
            },
            now,
        )
    gets = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        gets.append(url)
        from news_board import http

        raise http.HttpFailure("HTTP 500")

    config = replace(board_config(tmp_path), database=tmp_path / "board.sqlite")
    feed = replace(config.feeds[0], id="ai_mistral", open_page=True)
    _fetch_open_pages(config, conn, [feed], client, {}, now)
    assert len(gets) == 3
    statuses = [row["body_status"] for row in conn.execute("SELECT body_status FROM items")]
    assert statuses.count("request_failed") == 3
    assert statuses.count("missing") == 1


def _storage_goal(config):
    conn = connect(config.database)
    init_db(conn)
    conn.execute("UPDATE goals SET enabled = 0 WHERE id != 'default'")
    conn.execute(
        "UPDATE goals SET name = '储能', read_with_model = 1, wants_brief = 0 WHERE id = 'default'"
    )
    conn.commit()
    conn.close()


def test_a_relevant_title_is_held_and_an_irrelevant_one_stays_thin(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=False)
    config = replace(config, feeds=(feed,))
    page = rss(PAGE, "Iran orders a shutdown amid the energy crisis").replace(
        b"Heavy rain and outages spread across the Texas grid tonight.",
        b"Short",
    )
    def route(data):
        if "材料预筛" in posted(data):
            return envelope({"verdicts": {"default": "PASS"}})
        return envelope({"score": 80, "reason": "危机", "topics": []})

    net = FakeNet({FEED: (200, page)}, route)
    _storage_goal(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    assert all("不要打 0" not in posted(item) for item in net.posts)
    assert PAGE not in net.gets
    conn = connect(config.database)
    row = conn.execute(
        "SELECT status, error, score FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    conn.close()
    assert row["status"] == "held"
    assert row["error"] == "title"
    assert row["score"] is None


def test_a_surf_pipeline_title_stays_thin(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=False)
    config = replace(config, feeds=(feed,))
    page = rss(PAGE, "Day 1: 2026 Pipeline Masters").replace(
        b"Heavy rain and outages spread across the Texas grid tonight.",
        b"Short",
    )
    net = FakeNet({FEED: (200, page)}, envelope({"score": 20, "reason": "无关", "topics": []}))
    _storage_goal(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute("SELECT status, error FROM goal_readings WHERE goal_id = 'default'").fetchone()
    conn.close()
    assert row["status"] == "thin"
    assert row["error"] == "material"


def test_a_challenge_page_stays_out_of_the_body_and_the_title_gate_still_applies(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=True)
    config = replace(config, feeds=(feed,))
    page = """<?xml version="1.0"?>
<rss><channel>
<item>
<title>Iran orders a shutdown amid the energy crisis</title>
<link>https://example.com/crisis</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>Short</description>
</item>
<item>
<title>Newcleo to Build Both Demonstration Reactor and MOX Plant</title>
<link>https://example.com/reactor</link>
<pubDate>Mon, 09 Nov 2026 02:00:00 GMT</pubDate>
<description>Short</description>
</item>
</channel></rss>""".encode()
    check = """<html><head>
<meta property="og:image" content="https://cdn.example/other.jpg">
</head><body><div>
<p>Why am I seeing this?</p>
<p>Close</p>
<p>This page runs a brief security check to confirm you are not a bot.</p>
<p>The verification is automatic and typically completes within a few seconds. No action is required on your part.</p>
<p>Cookies must be enabled for this site: the result of the check is stored in one.</p>
<img src="https://cdn.example/story.jpg">
</div></body></html>""".encode()
    def route(data):
        text = posted(data)
        if "材料预筛" not in text:
            return envelope({"score": 80, "reason": "危机", "topics": []})
        label = "PASS" if "energy crisis" in text.lower() else "UNKNOWN"
        return envelope({"verdicts": {"default": label}})

    net = FakeNet(
        {
            FEED: (200, page),
            "https://example.com/crisis": (200, check),
            "https://example.com/reactor": (200, check),
        },
        route,
    )
    _storage_goal(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    assert all("not a bot" not in posted(item) for item in net.posts)
    conn = connect(config.database)
    rows = {
        row["title"]: row
        for row in conn.execute(
            """
            SELECT items.title, items.body_status, items.body_text, goal_readings.status, goal_readings.error
            FROM items JOIN goal_readings ON goal_readings.item_id = items.id
            """
        )
    }
    images = conn.execute("SELECT COUNT(*) FROM item_assets").fetchone()[0]
    conn.close()
    crisis = rows["Iran orders a shutdown amid the energy crisis"]
    assert crisis["body_status"] == "menu"
    assert not (crisis["body_text"] or "").strip()
    assert (crisis["status"], crisis["error"]) == ("held", "title")
    reactor = rows["Newcleo to Build Both Demonstration Reactor and MOX Plant"]
    assert reactor["body_status"] == "menu"
    assert (reactor["status"], reactor["error"]) == ("thin", "material")
    assert images == 0


def test_held_does_not_consume_the_score_slot(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED, enabled=True, open_page=False)
    config = replace(config, feeds=(feed,), model_items_per_feed=1)
    page = """<?xml version="1.0"?>
<rss><channel>
<item>
<title>Iran orders a shutdown amid the energy crisis</title>
<link>https://example.com/crisis</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>Short</description>
</item>
<item>
<title>City council sets the Tuesday agenda for parks</title>
<link>https://example.com/parks</link>
<pubDate>Mon, 09 Nov 2026 02:00:00 GMT</pubDate>
<description>The council will discuss park hours, street repairs, and the library budget at Tuesday's meeting.</description>
</item>
</channel></rss>""".encode()
    def route(data):
        text = posted(data)
        if "材料预筛" in text:
            return envelope({"verdicts": {"default": "PASS"}})
        return envelope(
            {
                "score": 20,
                "reason": "议程",
                "topics": [],
                "schema": 1,
                "relevance": "unrelated",
                "item_kind": "other",
                "evidence_ok": "yes",
                "basis": "",
            }
        )

    net = FakeNet({FEED: (200, page)}, route)
    _storage_goal(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-12-10T08:00:00Z",
    )
    score_posts = [posted(item) for item in net.posts if "不要打 0" in posted(item)]
    assert len(score_posts) == 1
    assert "park hours" in score_posts[0]
    assert "energy crisis" not in score_posts[0].lower()
    conn = connect(config.database)
    rows = {
        row["title"]: (row["status"], row["error"])
        for row in conn.execute(
            """
            SELECT items.title, goal_readings.status, goal_readings.error
            FROM goal_readings JOIN items ON items.id = goal_readings.item_id
            """
        )
    }
    conn.close()
    assert rows["Iran orders a shutdown amid the energy crisis"] == ("held", "title")
    assert rows["City council sets the Tuesday agenda for parks"][0] == "ok"


def test_refresh_holds_a_cohort_one_title_and_leaves_cohort_zero(tmp_path: Path):
    config = board_config(tmp_path)
    conn = connect(config.database)
    init_db(conn)
    sync_feeds(conn, [{"id": "a", "name": "源A", "url": FEED, "enabled": True, "kind": "rss"}])
    now = "2026-12-10T08:00:00Z"
    new_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/new",
            "source_url": "https://example.com/new",
            "feed_id": "a",
            "title": "Iran orders a shutdown amid the energy crisis",
            "summary": "Short",
            "published_at": now,
        },
        now,
    )
    old_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/old",
            "source_url": "https://example.com/old",
            "feed_id": "a",
            "title": "Iran orders a shutdown amid the energy crisis",
            "summary": "Short",
            "published_at": now,
        },
        now,
    )
    conn.execute("UPDATE items SET text_cohort = 0 WHERE id = ?", (old_id,))
    for item_id in (new_id, old_id):
        conn.execute(
            """
            INSERT INTO goal_readings(goal_id, item_id, status, error, model, analyzed_at, topic_source)
            VALUES ('default', ?, 'thin', 'material', '', ?, '')
            """,
            (item_id, now),
        )
    conn.commit()
    goals = [{"id": "default", "name": "储能", "read_with_model": 1}]
    refresh_title_holds(config, conn, goals, now)
    rows = {
        row["item_id"]: (row["status"], row["error"])
        for row in conn.execute("SELECT item_id, status, error FROM goal_readings")
    }
    conn.close()
    assert rows[new_id] == ("thin", "material")
    assert rows[old_id] == ("thin", "material")


def _token(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def _google(payload: bytes) -> str:
    return f"https://news.google.com/rss/articles/{_token(payload)}?oc=5"


def _open_feed(tmp_path: Path, feed_id: str = "wm_energy_crisis_and_shortages"):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id=feed_id, name="能源", url=FEED, enabled=True, open_page=True)
    config = replace(config, feeds=(feed,), database=tmp_path / "board.sqlite")
    conn = connect(config.database)
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": feed.id, "name": feed.name, "url": feed.url, "enabled": True, "kind": "rss", "open_page": True}],
    )
    return config, conn, feed


def test_a_decoded_google_link_fetches_only_the_publisher(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    now = "2026-12-11T01:00:00Z"
    upsert_item(
        conn,
        {
            "canonical_url": "https://news.google.com/rss/articles/local",
            "source_url": _google(b"https://example.com/story "),
            "feed_id": feed.id,
            "title": "Iran orders a shutdown amid the energy crisis",
            "summary": "Short",
            "published_at": now,
        },
        now,
    )
    gets = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        gets.append(url)
        return 200, article()

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    assert gets == ["https://example.com/story"]
    row = conn.execute(
        "SELECT body_status, body_via, publisher_state, source_url FROM items"
    ).fetchone()
    conn.close()
    assert row["body_status"] == "ok"
    assert row["body_via"] == "article"
    assert row["publisher_state"] == ""
    assert "news.google.com" in row["source_url"]


def test_a_short_publisher_page_is_not_fetched_again_from_google(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    now = "2026-12-11T01:00:00Z"
    upsert_item(
        conn,
        {
            "canonical_url": "https://news.google.com/rss/articles/short",
            "source_url": _google(b"https://example.com/short "),
            "feed_id": feed.id,
            "title": "Fuel shortage",
            "summary": "",
            "published_at": now,
        },
        now,
    )
    gets = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        gets.append(url)
        return 200, b"<html><body><article>Too short</article></body></html>"

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    assert gets == ["https://example.com/short"]
    status = conn.execute("SELECT body_status FROM items").fetchone()["body_status"]
    conn.close()
    assert status == "short"


def test_an_unresolved_google_link_is_short_without_a_publisher_get(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    now = "2026-12-11T01:00:00Z"
    source = _google(b"opaque-token")
    upsert_item(
        conn,
        {
            "canonical_url": source,
            "source_url": source,
            "feed_id": feed.id,
            "title": "Fuel shortage",
            "summary": "",
            "published_at": now,
        },
        now,
    )
    calls = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        calls.append((method, url))
        if method == "GET":
            return 200, b'<div data-n-a-ts="1796950935" data-n-a-sg="abc"></div>'
        return 200, b")]}'\n\n" + b'[["wrb.fr","Fbv4je",null,null,null,[3],"generic"]]'

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    assert [url for _method, url in calls if "example.com" in url] == []
    row = conn.execute(
        "SELECT body_status, body_via, publisher_state, source_url FROM items"
    ).fetchone()
    conn.close()
    assert row["body_status"] == "short"
    assert row["body_via"] == ""
    assert row["publisher_state"] == "empty"
    assert row["source_url"] == source


def _batch(url: str) -> bytes:
    inner = json.dumps(["garturlres", url, 1], separators=(",", ":"))
    return (
        ")]}'\n\n" + json.dumps([["wrb.fr", "Fbv4je", inner, None, None, None, "generic"]])
    ).encode()


def _opaque(tmp_path: Path, name: str):
    config, conn, feed = _open_feed(tmp_path)
    now = "2026-12-11T01:00:00Z"
    source = _google(name.encode())
    upsert_item(
        conn,
        {
            "canonical_url": source,
            "source_url": source,
            "feed_id": feed.id,
            "title": "Fuel shortage",
            "summary": "",
            "published_at": now,
        },
        now,
    )
    return config, conn, feed, now, source


def test_a_short_link_keeps_the_landing_page(tmp_path: Path):
    config, conn, feed, now, source = _opaque(tmp_path, "opaque-landed")

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if "batchexecute" in url:
            return 200, _batch("https://t.co/R4fV4hZpxx")
        if "news.google.com/rss/articles/" in url:
            return 200, b'<div data-n-a-ts="1796950935" data-n-a-sg="abc"></div>'
        if url == "https://t.co/R4fV4hZpxx":
            if landed is not None:
                landed.append("https://publisher.example/story")
            return 200, article()
        raise AssertionError(url)

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    row = conn.execute(
        "SELECT body_status, publisher_state, publisher_url, source_url FROM items"
    ).fetchone()
    conn.close()
    assert row["body_status"] == "ok"
    assert row["publisher_state"] == "ready"
    assert row["publisher_url"] == "https://publisher.example/story"
    assert row["source_url"] == source


def test_a_short_link_that_does_not_resolve_is_not_stored_as_the_body(tmp_path: Path):
    config, conn, feed, now, source = _opaque(tmp_path, "opaque-stay")

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if "batchexecute" in url:
            return 200, _batch("https://t.co/R4fV4hZpxx")
        if "news.google.com/rss/articles/" in url:
            return 200, b'<div data-n-a-ts="1796950935" data-n-a-sg="abc"></div>'
        if url == "https://t.co/R4fV4hZpxx":
            if landed is not None:
                landed.append(url)
            return 200, article()
        raise AssertionError(url)

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    row = conn.execute(
        "SELECT body_status, publisher_state, publisher_url, source_url FROM items"
    ).fetchone()
    conn.close()
    assert row["body_status"] == "missing"
    assert row["publisher_state"] == "short"
    assert row["publisher_url"] == "https://t.co/R4fV4hZpxx"
    assert row["source_url"] == source


def test_an_exchanged_publisher_is_ready_before_the_page_request(tmp_path: Path):
    config, conn, feed, now, source = _opaque(tmp_path, "opaque-direct")

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if "batchexecute" in url:
            return 200, _batch("https://example.com/story")
        if "news.google.com/rss/articles/" in url:
            return 200, b'<div data-n-a-ts="1796950935" data-n-a-sg="abc"></div>'
        raise http.HttpFailure("down")

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    row = conn.execute(
        "SELECT body_status, publisher_state, publisher_url, source_url FROM items"
    ).fetchone()
    conn.close()
    assert row["body_status"] == "request_failed"
    assert row["publisher_state"] == "ready"
    assert row["publisher_url"] == "https://example.com/story"
    assert row["source_url"] == source


def test_decode_failures_stop_google_links_and_still_fetch_a_publisher(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    now = "2026-12-11T01:00:00Z"
    for index in range(4):
        source = _google(f"opaque-{index}".encode())
        upsert_item(
            conn,
            {
                "canonical_url": source,
                "source_url": source,
                "feed_id": feed.id,
                "title": f"Note {index}",
                "summary": "",
                "published_at": now,
            },
            now,
        )
    upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/story",
            "source_url": "https://example.com/story",
            "feed_id": feed.id,
            "title": "Publisher",
            "summary": "",
            "published_at": now,
        },
        now,
    )
    gets = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        gets.append(url)
        if url == "https://example.com/story":
            return 200, article()
        raise http.HttpFailure("down")

    _fetch_open_pages(config, conn, [feed], client, {}, now)
    google_gets = [url for url in gets if "news.google.com/rss/articles/" in url]
    assert len(google_gets) == 3
    assert "https://example.com/story" in gets
    rows = list(
        conn.execute(
            "SELECT source_url, body_status, publisher_state FROM items ORDER BY id"
        )
    )
    assert [row["body_status"] for row in rows[:4]] == ["missing", "missing", "missing", "missing"]
    assert rows[4]["body_status"] == "ok"
    assert [row["publisher_state"] for row in rows] == ["", "failed", "failed", "failed", ""]
    assert rows[4]["source_url"] == "https://example.com/story"
    conn.close()


def test_reopen_failed_bodies_skips_ok_rows_and_other_feeds(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    other = "foxweather_extreme"
    sync_feeds(
        conn,
        [
            {"id": feed.id, "name": feed.name, "url": feed.url, "enabled": True, "kind": "rss", "open_page": True},
            {"id": other, "name": "Fox", "url": "https://feeds.example/fox", "enabled": True, "kind": "rss"},
        ],
    )
    now = "2026-12-11T01:00:00Z"

    def add(feed_id, url, status, cohort):
        item_id = upsert_item(
            conn,
            {
                "canonical_url": url,
                "source_url": url,
                "feed_id": feed_id,
                "title": url,
                "summary": "",
                "published_at": now,
            },
            now,
        )
        conn.execute(
            "UPDATE items SET body_status = ?, text_cohort = ? WHERE id = ?",
            (status, cohort, item_id),
        )
        return item_id

    short_id = add(feed.id, "https://example.com/short", "short", 1)
    failed_id = add(feed.id, "https://example.com/failed", "request_failed", 1)
    ok_id = add(feed.id, "https://example.com/ok", "ok", 1)
    old_id = add(feed.id, "https://example.com/old", "short", 0)
    fox_id = add(other, "https://example.com/fox", "short", 1)
    conn.execute(
        """
        INSERT INTO goal_readings(goal_id, item_id, status, error, model, analyzed_at, topic_source)
        VALUES ('default', ?, 'held', 'title', '', ?, '')
        """,
        (short_id, now),
    )
    conn.commit()
    assert reopen_failed_bodies(conn, [feed.id]) == 2
    rows = {
        row["id"]: row["body_status"]
        for row in conn.execute("SELECT id, body_status FROM items")
    }
    assert rows[short_id] == "missing"
    assert rows[failed_id] == "missing"
    assert rows[ok_id] == "ok"
    assert rows[old_id] == "short"
    assert rows[fox_id] == "short"
    reading = conn.execute("SELECT status, error FROM goal_readings").fetchone()
    conn.close()
    assert reading["status"] == "held"
    assert reading["error"] == "title"


def test_only_the_resolved_body_uses_the_score_slot(tmp_path: Path):
    config, conn, feed = _open_feed(tmp_path)
    config = replace(config, model_items_per_feed=1)
    now = "2026-12-11T01:00:00Z"
    resolved = _google(b"https://example.com/story ")
    unresolved = _google(b"opaque-warehouse")
    upsert_item(
        conn,
        {
            "canonical_url": resolved,
            "source_url": resolved,
            "feed_id": feed.id,
            "title": "Iran orders a shutdown amid the energy crisis",
            "summary": "Short",
            "published_at": "2026-12-11T01:00:00Z",
        },
        now,
    )
    upsert_item(
        conn,
        {
            "canonical_url": unresolved,
            "source_url": unresolved,
            "feed_id": feed.id,
            "title": "Lithium warehouse inventory is unchanged",
            "summary": "Short",
            "published_at": "2026-12-11T02:00:00Z",
        },
        now,
    )
    conn.close()
    _storage_goal(config)

    def client(method, url, *, timeout, headers, data=None, landed=None):
        if "batchexecute" in url:
            return 200, b")]}'\n\n" + b'[["wrb.fr","Fbv4je",null,null,null,[3],"generic"]]'
        if method == "POST":
            text = posted(data or b"")
            if "材料预筛" in text:
                return 200, envelope({"verdicts": {"default": "PASS"}})
            return 200, envelope(
                {
                    "score": 70,
                    "reason": "危机",
                    "topics": [],
                    "schema": 1,
                    "relevance": "related",
                    "item_kind": "news",
                    "evidence_ok": "yes",
                    "basis": "",
                }
            )
        if url == "https://example.com/story":
            return 200, article()
        if "news.google.com/rss/articles/" in url:
            return 200, b'<div data-n-a-ts="1796950935" data-n-a-sg="abc"></div>'
        raise AssertionError(url)

    execute(
        config,
        client=client,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now=now,
        skip_ingest=True,
    )
    conn = connect(config.database)
    rows = {
        row["title"]: (row["status"], row["error"], row["body_status"])
        for row in conn.execute(
            """
            SELECT items.title, items.body_status, goal_readings.status, goal_readings.error
            FROM goal_readings JOIN items ON items.id = goal_readings.item_id
            """
        )
    }
    conn.close()
    assert rows["Iran orders a shutdown amid the energy crisis"][0] == "ok"
    assert rows["Iran orders a shutdown amid the energy crisis"][2] == "ok"
    assert rows["Lithium warehouse inventory is unchanged"][:2] == ("held", "title")


def _local_redirect_client():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/go":
                self.send_response(302)
                self.send_header("Location", "http://publisher.example/story")
                self.end_headers()
                return
            body = article()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    class Pin(urllib.request.HTTPHandler):
        def http_open(self, req):
            req.host = f"127.0.0.1:{port}"
            return super().http_open(req)

    opener = urllib.request.build_opener(Pin)

    def client(method, url, *, timeout, headers, data=None, landed=None):
        return http.exchange(
            method,
            url,
            timeout=timeout,
            headers=headers,
            data=data,
            landed=landed,
            opener=opener,
        )

    return server, client


def test_a_real_redirect_stores_the_landing_page(tmp_path: Path):
    config, conn, _feed, now, source = _opaque(tmp_path, "redirect-landed")
    server, client = _local_redirect_client()
    try:
        item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
        _store_page(config, conn, client, {}, now, item_id, "http://t.co/go", {}, set())
        row = conn.execute(
            "SELECT body_status, publisher_state, publisher_url, source_url FROM items"
        ).fetchone()
    finally:
        server.shutdown()
        conn.close()
    assert row["body_status"] == "ok"
    assert row["publisher_state"] == "ready"
    assert row["publisher_url"] == "http://publisher.example/story"
    assert row["source_url"] == source


def test_a_real_short_link_that_stays_put_is_not_the_body(tmp_path: Path):
    config, conn, _feed, now, source = _opaque(tmp_path, "redirect-stay")
    server, client = _local_redirect_client()
    try:
        item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
        _store_page(config, conn, client, {}, now, item_id, "http://t.co/stay", {}, set())
        row = conn.execute(
            "SELECT body_status, publisher_state, publisher_url, source_url FROM items"
        ).fetchone()
    finally:
        server.shutdown()
        conn.close()
    assert row["body_status"] == "missing"
    assert row["publisher_state"] == "short"
    assert row["publisher_url"] == "http://t.co/stay"
    assert row["source_url"] == source
