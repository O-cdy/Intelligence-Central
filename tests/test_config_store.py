import sqlite3
from pathlib import Path

import pytest

from news_board.config import ConfigError, load_config
from news_board.store import (
    analysis_status,
    connect,
    init_db,
    save_analysis,
    sync_feeds,
    upsert_item,
)

ROOT = Path(__file__).parents[1]


def test_unknown_config_field_is_rejected_before_any_database():
    path = ROOT / "config.yaml"
    text = path.read_text(encoding="utf-8")
    broken = ROOT / "var" / "bad-config.yaml"
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_text(text + "\nextra: 1\n", encoding="utf-8")
    database = ROOT / "var" / "should-not-exist.sqlite"
    if database.exists():
        database.unlink()
    with pytest.raises(ConfigError, match="unknown"):
        load_config(broken)
    assert not database.exists()


def test_duplicate_feed_id_is_rejected():
    path = ROOT / "config.yaml"
    text = path.read_text(encoding="utf-8").replace("france24_weather", "ercc_echo_flash", 1)
    broken = ROOT / "var" / "duplicate-config.yaml"
    broken.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="duplicate feed id"):
        load_config(broken)


def test_real_config_loads_attribute_filters():
    config = load_config(ROOT / "config.yaml")
    assert config.title == "新闻日报"
    assert config.flag_enabled is True
    assert config.flag_label == "利好储能"
    assert config.attribute_filters == ("news_type",)
    assert len(config.feeds) == 5


def test_same_canonical_url_does_not_duplicate_or_overwrite_success(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    version = conn.execute("SELECT version FROM schema_meta").fetchone()["version"]
    assert version == 1
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item = {
        "canonical_url": "https://example.com/story",
        "source_url": "https://example.com/story?utm_source=rss",
        "feed_id": "fox",
        "title": "Storm",
        "summary": "A storm",
        "published_at": "2026-11-09T00:00:00Z",
    }
    first = upsert_item(conn, item, "2026-11-09T01:00:00Z")
    save_analysis(
        conn,
        first,
        {
            "status": "ok",
            "country_code": "US",
            "title_zh": "风暴",
            "summary_zh": "一场风暴",
            "score": 4,
            "reason": "停电",
            "storage_positive": True,
            "attributes": {"news_type": "灾害"},
        },
        "2026-11-09T01:00:00Z",
    )
    second = upsert_item(conn, {**item, "title": "Storm updated"}, "2026-11-09T02:00:00Z")
    wrote = save_analysis(
        conn,
        second,
        {
            "status": "ok",
            "country_code": "DE",
            "title_zh": "另一条",
            "summary_zh": "不该写入",
            "score": 1,
            "storage_positive": False,
        },
        "2026-11-09T02:00:00Z",
    )
    assert first == second
    assert wrote is False
    assert analysis_status(conn, first) == "ok"
    row = conn.execute(
        "SELECT title_zh, attributes FROM analyses WHERE item_id = ?",
        (first,),
    ).fetchone()
    assert row["title_zh"] == "风暴"
    assert '"news_type"' in row["attributes"]
    count = conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
    assert count == 1


def test_removed_feed_is_disabled_not_deleted(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {"id": "a", "name": "A", "url": "https://a.example/rss", "enabled": True},
            {"id": "b", "name": "B", "url": "https://b.example/rss", "enabled": True},
        ],
    )
    sync_feeds(conn, [{"id": "a", "name": "A2", "url": "https://a.example/rss", "enabled": True}])
    rows = {row["id"]: row["enabled"] for row in conn.execute("SELECT id, enabled FROM feeds")}
    assert rows == {"a": 1, "b": 0}


def test_failed_analysis_can_be_replaced(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/a",
            "source_url": "https://example.com/a",
            "feed_id": "fox",
            "title": "A",
            "summary": "",
            "published_at": None,
        },
        "2026-11-09T01:00:00Z",
    )
    save_analysis(conn, item_id, {"status": "failed", "error": "bad json"}, "2026-11-09T01:00:00Z")
    wrote = save_analysis(
        conn,
        item_id,
        {
            "status": "ok",
            "country_code": "FR",
            "title_zh": "标题",
            "summary_zh": "摘要",
            "score": 2,
            "storage_positive": False,
            "attributes": {},
        },
        "2026-11-09T02:00:00Z",
    )
    assert wrote is True
    assert analysis_status(conn, item_id) == "ok"
    conn.close()
    assert isinstance(sqlite3.connect(tmp_path / "board.sqlite"), sqlite3.Connection)
