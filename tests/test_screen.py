from pathlib import Path
from types import SimpleNamespace

from news_board.poll import _store_feed_items
from news_board.screen import is_section_page
from news_board.store import connect, init_db, list_board_records, sync_feeds, upsert_item


def test_a_ticker_section_is_not_a_report():
    assert is_section_page(
        "Talamore Mining Corp. (TALMF) Interactive Stock Chart - Yahoo Finance"
    )
    assert is_section_page(
        "Talamore Mining Corp. (TALMF) Company Profile & Facts - Yahoo Finance"
    )
    assert is_section_page("Talamore Mining Corp. (TALMF) Options Chain - Yahoo Finance")
    assert is_section_page(
        "Canadian Uranium Corp. (CANU.CN) Latest Press Releases & Corporate News - Yahoo Finance"
    )
    assert is_section_page("Options Chain - Yahoo Finance")


def test_a_real_headline_stays():
    assert not is_section_page("MLB, players set to resume talks today - The Mining Journal")
    assert not is_section_page(
        "Congo Reimposes Full Cobalt Export Ban as Prices Slide - BigGo Finance"
    )
    assert not is_section_page(
        "Options chain trading surged after the announcement - Reuters"
    )
    assert not is_section_page("")


def test_a_section_page_is_not_stored_and_an_old_one_leaves_the_board(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    chart = "https://example.com/chart"
    upsert_item(
        conn,
        {
            "canonical_url": chart,
            "source_url": chart,
            "feed_id": "fox",
            "title": "Talamore Mining Corp. (TALMF) Interactive Stock Chart - Yahoo Finance",
            "summary": "",
            "published_at": "2026-12-09T23:56:07Z",
        },
        "2026-12-10T00:00:18Z",
    )
    story = {
        "title": "Lithium mine opens in Chile - Reuters",
        "summary": "The site starts shipments.",
        "content": "",
        "source_url": "https://example.com/story",
        "canonical_url": "https://example.com/story",
        "published_at": "2026-12-09T23:51:10Z",
    }
    profile = {
        "title": "Talamore Mining Corp. (TALMF) Company Profile & Facts - Yahoo Finance",
        "summary": "",
        "content": "",
        "source_url": "https://example.com/profile",
        "canonical_url": "https://example.com/profile",
        "published_at": "2026-12-09T23:51:10Z",
    }
    _store_feed_items(
        SimpleNamespace(logs=tmp_path / "logs", retention_days=7, min_chars=200),
        conn,
        SimpleNamespace(id="fox"),
        [story, profile],
        [],
        "2026-12-10T00:05:00Z",
    )
    urls = [row["canonical_url"] for row in conn.execute("SELECT canonical_url FROM items")]
    assert "https://example.com/story" in urls
    assert "https://example.com/profile" not in urls
    assert chart in urls
    shown = [record["canonical_url"] for record in list_board_records(conn)]
    assert shown == ["https://example.com/story"]
    log = "\n".join(
        path.read_text(encoding="utf-8") for path in (tmp_path / "logs").glob("poll-*.log")
    )
    assert "section skip" in log
    assert "section skipped 1" in log
    conn.close()
