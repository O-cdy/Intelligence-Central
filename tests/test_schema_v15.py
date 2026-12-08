from pathlib import Path

from news_board.store import (
    add_run_account,
    connect,
    init_db,
    list_recent_runs,
    record_feed,
    replace_run_accounts,
    save_goal_reading,
    save_translation,
    set_run_counts,
    start_run,
    sync_feeds,
    upsert_item,
)


def _conn(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    return conn


def test_fresh_database_is_version_15_with_new_columns(tmp_path: Path):
    conn = _conn(tmp_path)
    version = conn.execute("SELECT version FROM schema_meta").fetchone()["version"]
    assert version == 15
    analyses = {row["name"] for row in conn.execute("PRAGMA table_info(analyses)")}
    readings = {row["name"] for row in conn.execute("PRAGMA table_info(goal_readings)")}
    runs = {row["name"] for row in conn.execute("PRAGMA table_info(poll_runs)")}
    feeds = {row["name"] for row in conn.execute("PRAGMA table_info(poll_run_feeds)")}
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "prompt_hash" in analyses and "model_spec_hash" in analyses
    assert "prompt_hash" in readings and "model_spec_hash" in readings
    assert "undated_count" in runs and "budget_stopped" in runs
    assert "error_class" in feeds
    assert "poll_run_accounts" in tables
    conn.close()


def test_version_14_gains_empty_hash_and_account_columns(tmp_path: Path):
    conn = _conn(tmp_path)
    conn.execute("UPDATE schema_meta SET version = 14")
    conn.execute("ALTER TABLE analyses DROP COLUMN prompt_hash")
    conn.execute("ALTER TABLE analyses DROP COLUMN model_spec_hash")
    conn.execute("ALTER TABLE goal_readings DROP COLUMN prompt_hash")
    conn.execute("ALTER TABLE goal_readings DROP COLUMN model_spec_hash")
    conn.execute("ALTER TABLE poll_runs DROP COLUMN undated_count")
    conn.execute("ALTER TABLE poll_runs DROP COLUMN budget_stopped")
    conn.execute("ALTER TABLE poll_run_feeds DROP COLUMN error_class")
    conn.execute("DROP TABLE poll_run_accounts")
    conn.commit()
    init_db(conn)
    assert conn.execute("SELECT version FROM schema_meta").fetchone()["version"] == 15
    analyses = {row["name"] for row in conn.execute("PRAGMA table_info(analyses)")}
    assert "prompt_hash" in analyses and "model_spec_hash" in analyses
    row = conn.execute(
        "SELECT prompt_hash, model_spec_hash FROM analyses LIMIT 1"
    ).fetchone()
    if row is not None:
        assert row["prompt_hash"] == ""
        assert row["model_spec_hash"] == ""
    conn.close()


def test_save_translation_appends_different_hashes_but_not_the_same_spec(tmp_path: Path):
    conn = _conn(tmp_path)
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
            "title": "Storm",
            "summary": "Rain",
            "published_at": "2026-11-09T01:00:00Z",
            "source_updated_at": None,
            "body_status": "ok",
            "body_text": "body",
        },
        "2026-11-09T01:00:00Z",
    )
    first = {
        "title_zh": "风暴",
        "title_en": "Storm",
        "summary_zh": "下雨",
        "summary_en": "Rain",
        "brief_grade": "lede",
        "model": "m1",
        "prompt_hash": "aaaa",
        "model_spec_hash": "ssss",
    }
    assert save_translation(conn, item_id, first, "2026-11-09T02:00:00Z")
    # Same hashes on a blocked rewrite are not appended because the body is already titled.
    # A lede may be replaced once by a body brief; that path appends a different hash.
    second = {
        "title_zh": "风暴二",
        "title_en": "Storm two",
        "summary_zh": "要点",
        "summary_en": "Brief",
        "brief_grade": "body",
        "model": "m1",
        "prompt_hash": "aaaa",
        "model_spec_hash": "ssss",
    }
    assert save_translation(conn, item_id, second, "2026-11-09T03:00:00Z")
    row = conn.execute(
        "SELECT prompt_hash, model_spec_hash, model, brief_grade FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    assert row["brief_grade"] == "body"
    assert row["prompt_hash"] == "aaaa"
    assert row["model_spec_hash"] == "ssss"
    assert row["model"] == "m1"

    conn.execute(
        "UPDATE analyses SET brief_grade = 'lede', title_zh = '风暴', prompt_hash = 'aaaa', "
        "model_spec_hash = 'ssss', model = 'm1' WHERE item_id = ?",
        (item_id,),
    )
    conn.commit()
    third = {
        "title_zh": "风暴三",
        "title_en": "Storm three",
        "summary_zh": "新要点",
        "summary_en": "New brief",
        "brief_grade": "body",
        "model": "m2",
        "prompt_hash": "bbbb",
        "model_spec_hash": "tttt",
    }
    assert save_translation(conn, item_id, third, "2026-11-09T04:00:00Z")
    row = conn.execute(
        "SELECT prompt_hash, model_spec_hash, model FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    assert row["prompt_hash"] == "aaaa,bbbb"
    assert row["model_spec_hash"] == "ssss,tttt"
    assert row["model"] == "m1,m2"
    conn.close()


def test_save_goal_reading_stores_hashes(tmp_path: Path):
    conn = _conn(tmp_path)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/b",
            "source_url": "https://example.com/b",
            "feed_id": "fox",
            "title": "Storm",
            "summary": "Rain",
            "published_at": "2026-11-09T01:00:00Z",
            "source_updated_at": None,
            "body_status": "missing",
            "body_text": "",
        },
        "2026-11-09T01:00:00Z",
    )
    save_goal_reading(
        conn,
        "default",
        item_id,
        {
            "status": "ok",
            "title_zh": "风暴",
            "title_en": "Storm",
            "summary_zh": "下雨",
            "summary_en": "Rain",
            "score": 80,
            "reason": "停电",
            "model": "m1",
            "error": "",
            "topics": [],
            "prompt_hash": "ph",
            "model_spec_hash": "mh",
        },
        "2026-11-09T02:00:00Z",
    )
    row = conn.execute(
        "SELECT prompt_hash, model_spec_hash, score FROM goal_readings "
        "WHERE goal_id = 'default' AND item_id = ?",
        (item_id,),
    ).fetchone()
    assert row["prompt_hash"] == "ph"
    assert row["model_spec_hash"] == "mh"
    assert row["score"] == 80
    conn.close()


def test_run_accounts_error_class_and_budget_flags(tmp_path: Path):
    conn = _conn(tmp_path)
    sync_feeds(
        conn,
        [{"id": "fox", "name": "Fox", "url": "https://example.com/rss", "enabled": True}],
    )
    run_id = start_run(conn, "2026-11-09T01:00:00Z", task_id="", trigger="manual")
    record_feed(conn, run_id, "fox", "failed", "HTTP 500", 0, "http")
    set_run_counts(conn, run_id, undated_count=2, budget_stopped=3)
    add_run_account(conn, run_id, "feed_http", 1)
    add_run_account(conn, run_id, "feed_http", 1)
    replace_run_accounts(conn, run_id, {"feed_http": 2, "items_undated": 2, "score_ok": 0})
    recent = list_recent_runs(conn)
    assert recent[0]["undated_count"] == 2
    assert recent[0]["budget_stopped"] == 3
    assert recent[0]["accounts"] == {"feed_http": 2, "items_undated": 2}
    assert recent[0]["feeds"] == [
        {
            "feed_id": "fox",
            "status": "failed",
            "error": "HTTP 500",
            "item_count": 0,
            "error_class": "http",
        }
    ]
    conn.close()
