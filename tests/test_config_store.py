import sqlite3
from pathlib import Path

import pytest

from news_board.config import ConfigError, load_config
from news_board.store import (
    analysis_status,
    begin_fire,
    connect,
    finish_fire,
    has_fire,
    init_db,
    list_board_records,
    list_recent_runs,
    record_feed,
    save_analysis,
    save_goal_reading,
    start_run,
    sync_feeds,
    upsert_item,
)

ROOT = Path(__file__).parents[1]


def test_unknown_config_field_is_rejected_before_any_database(tmp_path: Path):
    path = ROOT / "config.yaml"
    text = path.read_text(encoding="utf-8")
    broken = tmp_path / "bad-config.yaml"
    broken.write_text(text + "\nextra: 1\n", encoding="utf-8")
    database = tmp_path / "should-not-exist.sqlite"
    with pytest.raises(ConfigError, match="unknown"):
        load_config(broken)
    assert not database.exists()


def test_duplicate_feed_id_is_rejected(tmp_path: Path):
    path = ROOT / "config.yaml"
    text = path.read_text(encoding="utf-8").replace("france24_weather", "ercc_echo_flash", 1)
    broken = tmp_path / "duplicate-config.yaml"
    broken.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="duplicate feed id"):
        load_config(broken)


def test_board_export_days_defaults_to_30_and_reads_override(tmp_path: Path):
    text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    without = tmp_path / "without.yaml"
    without.write_text(text.replace("  export_days: 30\n", ""), encoding="utf-8")
    assert load_config(without).export_days == 30
    override = tmp_path / "override.yaml"
    override.write_text(text.replace("export_days: 30", "export_days: 14"), encoding="utf-8")
    assert load_config(override).export_days == 14
    broken = tmp_path / "broken.yaml"
    broken.write_text(text.replace("export_days: 30", "export_days: x"), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(broken)


def test_http_max_response_bytes_defaults_and_reads_override(tmp_path: Path):
    text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    without = tmp_path / "without.yaml"
    without.write_text(text.replace("  max_response_bytes: 10000000\n", ""), encoding="utf-8")
    assert load_config(without).max_response_bytes == 10_000_000
    override = tmp_path / "override.yaml"
    override.write_text(
        text.replace("max_response_bytes: 10000000", "max_response_bytes: 2000000"),
        encoding="utf-8",
    )
    assert load_config(override).max_response_bytes == 2_000_000
    broken = tmp_path / "broken.yaml"
    broken.write_text(
        text.replace("max_response_bytes: 10000000", "max_response_bytes: x"), encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        load_config(broken)


def test_real_config_loads_attribute_filters():
    config = load_config(ROOT / "config.yaml")
    assert config.title == "Intelligence Central"
    assert config.flag_enabled is False
    assert config.flag_label == ""
    assert config.attribute_filters == ()
    ids = {feed.id for feed in config.feeds}
    assert {
        "ercc_echo_flash",
        "france24_weather",
        "thelocal_weather",
        "foxweather_weather_news",
        "foxweather_extreme",
    } <= ids
    assert any(feed.url.startswith("https://news.google.com/rss/search") for feed in config.feeds)
    assert len(config.feeds) > 100


def test_same_canonical_url_does_not_duplicate_or_overwrite_success(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    version = conn.execute("SELECT version FROM schema_meta").fetchone()["version"]
    assert version == 22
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


def test_new_topic_stays_on_the_goal_reading(tmp_path: Path):
    from news_board.store import save_goal_reading, save_indicator

    conn = connect(tmp_path / "topics.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    save_indicator(
        conn,
        {"id": "energy", "vocabulary": "topic", "name": "能源", "definition": "供电和燃料。"},
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/energy",
            "source_url": "https://example.com/energy",
            "feed_id": "fox",
            "title": "Energy",
            "summary": "",
            "published_at": None,
        },
        "2026-11-12T00:00:00Z",
    )
    result = {
        "status": "ok",
        "country_code": "FR",
        "title_zh": "能源",
        "summary_zh": "供电受影响。",
        "score": 3,
        "reason": "供电",
        "topics": ["outage", "energy"],
    }
    assert save_analysis(conn, item_id, result, "2026-11-12T00:00:00Z") is True
    save_goal_reading(conn, "default", item_id, result, "2026-11-12T00:00:00Z")
    stored = [
        row["topic_id"]
        for row in conn.execute(
            """
            SELECT topic_id FROM goal_reading_topics
            WHERE goal_id = 'default' AND item_id = ?
            ORDER BY topic_id
            """,
            (item_id,),
        )
    ]
    assert stored == ["energy", "outage"]
    conn.close()


def test_goal_keeps_an_ordered_model_list(tmp_path: Path):
    from news_board.store import get_goal, goal_model_names, update_goal

    conn = connect(tmp_path / "models.sqlite")
    init_db(conn)
    goal = get_goal(conn, "default")
    goal["translate_model"] = ["first", "second"]
    update_goal(conn, goal)
    stored = get_goal(conn, "default")["translate_model"]
    assert goal_model_names(stored) == ["first", "second"]
    goal["translate_model"] = "only-one"
    update_goal(conn, goal)
    assert get_goal(conn, "default")["translate_model"] == "only-one"
    conn.close()


def test_version_1_database_keeps_rows_when_run_columns_are_added(tmp_path: Path):
    conn = connect(tmp_path / "legacy.sqlite")
    conn.executescript(
        """
        CREATE TABLE schema_meta (version INTEGER PRIMARY KEY);
        INSERT INTO schema_meta(version) VALUES (1);
        CREATE TABLE feeds (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            url TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE items (
            id INTEGER PRIMARY KEY,
            canonical_url TEXT NOT NULL UNIQUE,
            source_url TEXT NOT NULL,
            feed_id TEXT NOT NULL REFERENCES feeds(id),
            title TEXT NOT NULL,
            summary TEXT,
            published_at TEXT,
            body_status TEXT NOT NULL,
            body_text TEXT,
            first_seen_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE poll_runs (
            id INTEGER PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL
        );
        INSERT INTO feeds(id, name, url, enabled)
            VALUES ('fox', 'Fox', 'https://example.com/rss', 1);
        INSERT INTO items(
            canonical_url, source_url, feed_id, title, summary, published_at,
            body_status, body_text, first_seen_at, updated_at
        ) VALUES (
            'https://example.com/story', 'https://example.com/story', 'fox', 'Storm',
            '', '2026-11-09T00:00:00Z', 'missing', NULL,
            '2026-11-09T01:00:00Z', '2026-11-09T01:00:00Z'
        );
        INSERT INTO poll_runs(id, started_at, finished_at, status)
            VALUES (4, '2026-11-09T01:00:00Z', NULL, 'running');
        """
    )
    init_db(conn)
    version = conn.execute("SELECT version FROM schema_meta").fetchone()["version"]
    assert version == 22
    run = conn.execute("SELECT * FROM poll_runs WHERE id = 4").fetchone()
    assert run["started_at"] == "2026-11-09T01:00:00Z"
    assert run["finished_at"] is None
    assert run["status"] == "running"
    assert run["task_id"] == ""
    assert run["trigger"] == ""
    assert conn.execute("SELECT COUNT(*) AS n FROM poll_runs").fetchone()["n"] == 1
    item = conn.execute("SELECT title FROM items").fetchone()
    assert item["title"] == "Storm"
    names = {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
    assert "source_updated_at" in names
    init_db(conn)
    assert conn.execute("SELECT version FROM schema_meta").fetchone()["version"] == 22
    again = conn.execute("SELECT task_id, trigger FROM poll_runs WHERE id = 4").fetchone()
    assert again["task_id"] == ""
    assert again["trigger"] == ""


def test_version_2_upgrade_seeds_tags_without_retagging(tmp_path: Path):
    conn = connect(tmp_path / "v2.sqlite")
    init_db(conn)
    conn.execute("UPDATE schema_meta SET version = 2")
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/old",
            "source_url": "https://example.com/old",
            "feed_id": "fox",
            "title": "Old",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    save_analysis(
        conn,
        item_id,
        {
            "status": "ok",
            "country_code": "US",
            "title_zh": "旧稿",
            "summary_zh": "已经成功。",
            "score": 3,
            "reason": "",
            "storage_positive": True,
            "attributes": {},
        },
        "2026-11-09T01:00:00Z",
    )
    conn.commit()
    init_db(conn)
    assert conn.execute("SELECT version FROM schema_meta").fetchone()["version"] == 22
    names = {
        row["name"]
        for row in conn.execute(
            """
            SELECT name FROM indicators
            WHERE vocabulary = 'topic' AND id IN ('extreme_weather', 'war', 'geopolitics', 'outage')
            """
        )
    }
    assert names == {"极端天气", "战争", "地缘政治", "停电"}
    assert "利好储能" not in names
    assert conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_tags'"
    ).fetchone() is None
    kept = conn.execute(
        "SELECT title_zh, storage_positive FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    assert kept["title_zh"] == "旧稿"
    assert kept["storage_positive"] == 1
    again = save_analysis(
        conn,
        item_id,
        {
            "status": "ok",
            "country_code": "US",
            "title_zh": "被重写",
            "summary_zh": "不应该发生。",
            "score": 1,
            "reason": "",
            "topics": ["outage"],
            "attributes": {},
        },
        "2026-11-09T02:00:00Z",
    )
    assert again is False
    assert conn.execute("SELECT title_zh FROM analyses").fetchone()["title_zh"] == "旧稿"


def test_version_3_upgrade_copies_the_ok_reading_without_a_model(tmp_path: Path):
    from news_board.store import delete_indicator, save_indicator

    conn = connect(tmp_path / "v3.sqlite")
    init_db(conn)
    conn.execute("DELETE FROM goals WHERE id = 'default'")
    conn.commit()
    conn.execute("UPDATE schema_meta SET version = 3")
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/old",
            "source_url": "https://example.com/old",
            "feed_id": "fox",
            "title": "European Union budget",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    save_analysis(
        conn,
        item_id,
        {
            "status": "ok",
            "country_code": "EU",
            "title_zh": "旧稿",
            "summary_zh": "已经成功。",
            "score": 3,
            "reason": "旧理由",
            "tags": ["war"],
            "attributes": {},
        },
        "2026-11-09T01:00:00Z",
    )
    conn.execute(
        """
        CREATE TABLE item_tags (
            item_id INTEGER NOT NULL,
            tag_id TEXT NOT NULL,
            vocab_version INTEGER NOT NULL,
            PRIMARY KEY (item_id, tag_id)
        )
        """
    )
    conn.execute(
        "INSERT INTO item_tags(item_id, tag_id, vocab_version) VALUES (?, 'war', 1)",
        (item_id,),
    )
    conn.commit()
    init_db(conn)
    copied = conn.execute(
        "SELECT title_zh, summary_zh, score FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    assert copied["title_zh"] == "旧稿"
    assert copied["summary_zh"] == "已经成功。"
    assert copied["score"] == 60
    assert conn.execute("SELECT COUNT(*) AS n FROM goal_readings").fetchone()["n"] == 1
    tag = conn.execute(
        "SELECT topic_id FROM goal_reading_topics WHERE goal_id = 'default'"
    ).fetchone()
    assert tag["topic_id"] == "war"
    init_db(conn)
    assert conn.execute("SELECT COUNT(*) AS n FROM goal_readings").fetchone()["n"] == 1
    place = conn.execute("SELECT name FROM indicators WHERE id = 'EU'").fetchone()
    assert place["name"] == "欧盟"
    save_indicator(
        conn,
        {"id": "market-a", "vocabulary": "place", "name": "某市场", "kind": "market"},
    )
    save_indicator(
        conn,
        {
            "id": "child-a",
            "vocabulary": "place",
            "name": "下级",
            "kind": "country",
            "parent_id": "market-a",
        },
    )
    with pytest.raises(ValueError, match="还有下级"):
        delete_indicator(conn, "market-a")
    with pytest.raises(ValueError, match="已经有新闻用这个地点"):
        delete_indicator(conn, "EU")


def test_version_5_backfill_rewrites_country_and_keeps_the_score(tmp_path: Path):
    conn = connect(tmp_path / "v5.sqlite")
    init_db(conn)
    conn.execute("UPDATE schema_meta SET version = 4")
    conn.commit()
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    texas = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/texas",
            "source_url": "https://example.com/texas",
            "feed_id": "fox",
            "title": "Storm hits Texas",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    both = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/both",
            "source_url": "https://example.com/both",
            "feed_id": "fox",
            "title": "Brazil and France open talks",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    save_analysis(
        conn,
        texas,
        {
            "status": "ok",
            "country_code": "FR",
            "title_zh": "德克萨斯风暴",
            "summary_zh": "已经写好。",
            "score": 4,
            "reason": "风暴",
            "tags": [],
            "attributes": {},
        },
        "2026-11-09T01:00:00Z",
    )
    save_analysis(
        conn,
        both,
        {
            "status": "ok",
            "country_code": "US",
            "title_zh": "两国会谈",
            "summary_zh": "已经写好。",
            "score": 2,
            "reason": "外交",
            "tags": [],
            "attributes": {},
        },
        "2026-11-09T01:00:00Z",
    )
    init_db(conn)
    assert conn.execute("SELECT version FROM schema_meta").fetchone()["version"] == 22
    kept = conn.execute(
        "SELECT country_code, score, title_zh FROM analyses WHERE item_id = ?",
        (texas,),
    ).fetchone()
    assert kept["country_code"] == "US"
    assert kept["score"] == 80
    assert kept["title_zh"] == "德克萨斯风暴"
    ambiguous = conn.execute(
        "SELECT country_code, score FROM analyses WHERE item_id = ?",
        (both,),
    ).fetchone()
    assert ambiguous["country_code"] == "UN"
    assert ambiguous["score"] == 40


def test_start_run_stores_plan_and_fire_slot_is_once(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    older = start_run(conn, "2026-11-10T00:00:00Z", task_id="daily", trigger="schedule")
    newer = start_run(conn, "2026-11-10T01:00:00Z", task_id="hourly", trigger="manual")
    stored = conn.execute(
        "SELECT task_id, trigger FROM poll_runs WHERE id = ?",
        (older,),
    ).fetchone()
    assert stored["task_id"] == "daily"
    assert stored["trigger"] == "schedule"
    begin_fire(conn, "daily", "2026-11-10", "2026-11-10T00:00:00Z")
    assert has_fire(conn, "daily", "2026-11-10") is True
    begin_fire(conn, "daily", "2026-11-10", "2026-11-10T09:00:00Z")
    fires = conn.execute("SELECT started_at, status, error FROM task_fires").fetchall()
    assert len(fires) == 1
    assert fires[0]["started_at"] == "2026-11-10T00:00:00Z"
    assert fires[0]["status"] == "running"
    assert fires[0]["error"] == ""
    finish_fire(conn, "daily", "2026-11-10", "partial", "one feed failed")
    done = conn.execute("SELECT status, error FROM task_fires").fetchone()
    assert done["status"] == "partial"
    assert done["error"] == "one feed failed"
    record_feed(conn, newer, "fox", "ok", "", 2)
    recent = list_recent_runs(conn)
    assert [item["id"] for item in recent] == [newer, older]
    assert recent[0]["started_at"] == "2026-11-10T01:00:00Z"
    assert recent[0]["finished_at"] is None
    assert recent[0]["status"] == "running"
    assert recent[0]["task_id"] == "hourly"
    assert recent[0]["trigger"] == "manual"
    assert recent[0]["feeds"] == [
        {"feed_id": "fox", "status": "ok", "error": "", "item_count": 2, "error_class": ""}
    ]
    assert recent[0]["undated_count"] == 0
    assert recent[0]["budget_stopped"] == 0
    assert recent[0]["accounts"] == {}
    assert recent[1]["feeds"] == []


def test_version_6_keeps_a_finished_reading_and_rules_the_rest(tmp_path: Path):
    conn = connect(tmp_path / "v6.sqlite")
    init_db(conn)
    conn.execute("UPDATE schema_meta SET version = 5")
    conn.execute("UPDATE goals SET read_with_model = 1")
    conn.commit()
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    done = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/done",
            "source_url": "https://example.com/done",
            "feed_id": "fox",
            "title": "Storm hits Texas",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    save_goal_reading(
        conn,
        "default",
        done,
        {
            "status": "ok",
            "title_zh": "德克萨斯风暴",
            "summary_zh": "已经写好。",
            "score": 4,
            "reason": "风暴",
            "tags": [],
        },
        "2026-11-09T01:00:00Z",
    )
    fresh = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/out",
            "source_url": "https://example.com/out",
            "feed_id": "fox",
            "title": "Power outage in Texas",
            "summary": "",
            "published_at": "2026-11-09T02:00:00Z",
        },
        "2026-11-09T02:00:00Z",
    )
    init_db(conn)
    assert conn.execute("SELECT version FROM schema_meta").fetchone()["version"] == 22
    assert conn.execute("SELECT read_with_model FROM goals").fetchone()["read_with_model"] == 0
    kept = conn.execute(
        "SELECT status, score, title_zh, topic_source FROM goal_readings WHERE item_id = ?",
        (done,),
    ).fetchone()
    assert kept["status"] == "ok"
    assert kept["score"] == 80
    assert kept["title_zh"] == "德克萨斯风暴"
    assert kept["topic_source"] == "model"
    ruled = conn.execute(
        "SELECT status, score, topic_source FROM goal_readings WHERE item_id = ?",
        (fresh,),
    ).fetchone()
    assert ruled["status"] == "rule"
    assert ruled["score"] is None
    assert ruled["topic_source"] == "rule"
    tags = conn.execute(
        "SELECT topic_id FROM goal_reading_topics WHERE item_id = ?",
        (fresh,),
    ).fetchall()
    assert [row["topic_id"] for row in tags] == ["outage"]


def test_shared_title_is_copied_and_the_task_keeps_its_score(tmp_path: Path):
    from news_board.store import assign_country, save_goal_reading

    conn = connect(tmp_path / "titles.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/storm",
            "source_url": "https://example.com/storm",
            "feed_id": "fox",
            "title": "Storm",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T01:00:00Z",
    )
    assign_country(conn, item_id, "US", "2026-11-09T01:00:00Z")
    save_goal_reading(
        conn,
        "default",
        item_id,
        {
            "status": "ok",
            "title_zh": "风暴",
            "title_en": "Storm",
            "summary_zh": "停电。",
            "summary_en": "Outage.",
            "score": 4,
            "reason": "停电",
            "tags": ["outage"],
            "model": "m",
        },
        "2026-11-09T01:00:00Z",
    )
    conn.execute(
        "UPDATE analyses SET status = 'pending', title_zh = NULL, score = 4 WHERE item_id = ?",
        (item_id,),
    )
    conn.commit()
    init_db(conn)
    shared = conn.execute(
        "SELECT status, title_zh, score FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    kept = conn.execute(
        "SELECT title_zh, score FROM goal_readings WHERE goal_id = 'default'"
    ).fetchone()
    assert shared["status"] == "ok"
    assert shared["title_zh"] == "风暴"
    assert shared["score"] == 4
    assert kept["title_zh"] == "风暴"
    assert kept["score"] == 4


def test_pilot_file_scopes_both_tasks_and_leaves_the_model_off(tmp_path: Path):
    from news_board.store import apply_goal_file, get_goal

    conn = connect(tmp_path / "pilot.sqlite")
    init_db(conn)
    apply_goal_file(conn, ROOT / "data" / "pilot-goal.json")
    default = get_goal(conn, "default")
    storage = get_goal(conn, "disaster")
    assert default["feed_ids"] == storage["feed_ids"]
    assert "ercc_echo_flash" in default["feed_ids"]
    assert "foxweather_extreme" in default["feed_ids"]
    assert "wm_oil_and_gas_2" not in default["feed_ids"]
    assert default["read_with_model"] is False
    assert storage["read_with_model"] is False
    assert storage["name"] == "灾害&地缘政治"
    assert storage["topic_ids"] == ["extreme_weather", "outage", "geopolitics", "supply_risk"]
    assert "supply_risk" in storage["score_prompt"]
    assert "basis" in storage["score_prompt"]
    assert storage["name_en"] == "Disasters and geopolitics"
    assert "天气" in storage["score_prompt"]
    assert "地缘政治" in storage["score_prompt"]
    assert "利好储能" in storage["score_prompt"]
    assert "只按这条新闻对储能和供电的影响来打" not in storage["score_prompt"]
    assert "按范围打 40 到 80" not in storage["score_prompt"]


def _story(url: str, title: str, published, updated=None) -> dict:
    return {
        "canonical_url": url,
        "source_url": url,
        "feed_id": "fox",
        "title": title,
        "summary": "",
        "published_at": published,
        "source_updated_at": updated,
    }


def test_publish_time_stays_and_a_later_source_update_is_kept(tmp_path: Path):
    conn = connect(tmp_path / "times.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    kept = "https://example.com/kept"
    upsert_item(conn, _story(kept, "First", "2026-11-17T00:00:00Z"), "2026-11-17T01:00:00Z")
    upsert_item(
        conn,
        _story(kept, "First", "2026-11-18T00:53:51Z", "2026-11-18T00:53:51Z"),
        "2026-11-18T01:00:00Z",
    )
    upsert_item(conn, _story(kept, "First", "2026-11-19T00:00:00Z"), "2026-11-19T01:00:00Z")
    row = conn.execute(
        "SELECT published_at, source_updated_at FROM items WHERE canonical_url = ?",
        (kept,),
    ).fetchone()
    assert row["published_at"] == "2026-11-17T00:00:00Z"
    assert row["source_updated_at"] == "2026-11-18T00:53:51Z"
    upsert_item(
        conn,
        _story(kept, "First", "2026-11-17T00:00:00Z", "2026-11-18T12:00:00Z"),
        "2026-11-18T13:00:00Z",
    )
    moved = conn.execute(
        "SELECT published_at, source_updated_at FROM items WHERE canonical_url = ?",
        (kept,),
    ).fetchone()
    assert moved["published_at"] == "2026-11-17T00:00:00Z"
    assert moved["source_updated_at"] == "2026-11-18T12:00:00Z"

    filled = "https://example.com/filled"
    upsert_item(conn, _story(filled, "Later", None), "2026-11-17T01:00:00Z")
    upsert_item(
        conn,
        _story(filled, "Later", "2026-11-17T02:00:00Z"),
        "2026-11-17T03:00:00Z",
    )
    blank = conn.execute(
        "SELECT published_at FROM items WHERE canonical_url = ?",
        (filled,),
    ).fetchone()
    assert blank["published_at"] == "2026-11-17T02:00:00Z"

    only = "https://example.com/only-update"
    upsert_item(
        conn,
        _story(only, "Updated", None, "2026-11-18T00:53:51Z"),
        "2026-11-18T01:00:00Z",
    )
    records = list_board_records(conn)
    order = [record["canonical_url"] for record in records]
    assert order.index(only) < order.index(kept)
