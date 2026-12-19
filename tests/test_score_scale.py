"""Hundred-point scores, topic fields, and the PV ingest gate."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from news_board.admin import AdminApp
from news_board.overlay import OverlayError
from news_board.poll import _store_feed_items
from news_board.render import build_snapshot
from news_board.store import (
    connect,
    create_goal,
    get_goal,
    init_db,
    list_goals,
    save_analysis,
    save_goal_reading,
    set_goal_enabled,
    sync_feeds,
    update_goal,
    upsert_item,
)
from news_board.store.goals import rule_topics_for_goal
from news_board.topics import text_hits


def _config(tmp_path: Path):
    return SimpleNamespace(logs=tmp_path / "logs", retention_days=7, min_chars=200)


def _pv(conn):
    goal = get_goal(conn, "pv")
    assert goal is not None
    assert goal["enabled"] is False
    set_goal_enabled(conn, "pv", True)
    return get_goal(conn, "pv")


def test_old_scores_are_multiplied_once(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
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
            "title": "Old score",
            "summary": "",
            "published_at": "2026-11-09T00:00:00Z",
        },
        "2026-11-09T00:00:00Z",
    )
    save_analysis(
        conn,
        item_id,
        {"status": "ok", "score": 1, "reason": "旧", "title_zh": "旧", "summary_zh": "旧"},
        "2026-11-09T01:00:00Z",
    )
    save_goal_reading(
        conn,
        "default",
        item_id,
        {"status": "ok", "score": 4, "reason": "旧", "topics": []},
        "2026-11-09T01:00:00Z",
    )
    conn.execute("UPDATE schema_meta SET version = 12")
    conn.commit()
    init_db(conn)
    reading = conn.execute(
        "SELECT score FROM goal_readings WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    shared = conn.execute(
        "SELECT score FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    assert reading["score"] == 80
    assert shared["score"] == 20
    init_db(conn)
    again = conn.execute(
        "SELECT score FROM goal_readings WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    assert again["score"] == 80
    conn.close()


def test_storage_prompt_is_replaced_from_the_nested_file(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    create_goal(conn, {"id": "disaster", "name": "灾害&地缘政治", "score_prompt": "分数是 1 到 5 的整数"})
    conn.execute("UPDATE schema_meta SET version = 12")
    conn.commit()
    init_db(conn)
    prompt = get_goal(conn, "disaster")["score_prompt"]
    assert prompt.startswith("分数是 1 到 100")
    assert "topics" in prompt
    conn.close()


def test_snapshot_lists_only_topics_on_the_exported_items():
    snapshot = build_snapshot(
        [
            {
                "title": "Storm",
                "status": "ok",
                "id": 1,
                "published_at": "2026-11-09T01:00:00Z",
                "readings": {
                    "default": {
                        "status": "rule",
                        "score": 80,
                        "topic_source": "rule",
                        "topics": [{"id": "outage", "name": "停电"}],
                    }
                },
            }
        ],
        generated_at="2026-11-09T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻",
        flag_label="",
        recent_days=7,
        page_size=10,
        attribute_filters=[],
        topic_catalog=[
            {"id": "outage", "name": "停电", "parent_id": ""},
            {"id": "pv", "name": "光储", "parent_id": ""},
            {"id": "pv_subsidy", "name": "补贴激励", "parent_id": "pv"},
        ],
    )
    assert snapshot["legacy_min_until"] == "2027-02-24"
    assert [topic["id"] for topic in snapshot["topics"]] == ["outage"]
    assert "tags" not in snapshot
    reading = snapshot["items"][0]["readings"]["default"]
    assert reading["topics"][0]["id"] == "outage"
    assert "tags" not in reading
    assert reading["topic_source"] == "rule"


def test_pv_gate_stores_a_hit_and_logs_a_miss(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "pv_mag_fr", "name": "FR", "url": "https://example.com/fr", "enabled": True}],
    )
    goal = _pv(conn)
    kept = {
        "title": "Le photovoltaïque progresse",
        "summary": "Une nouvelle centrale.",
        "content": "",
        "source_url": "https://example.com/hit",
        "canonical_url": "https://example.com/hit",
        "published_at": "2026-11-09T00:00:00Z",
    }
    missed = {
        "title": "Un match de football",
        "summary": "Le score final.",
        "content": "",
        "source_url": "https://example.com/miss",
        "canonical_url": "https://example.com/miss",
        "published_at": "2026-11-09T00:00:00Z",
    }
    _store_feed_items(
        _config(tmp_path),
        conn,
        SimpleNamespace(id="pv_mag_fr"),
        [kept, missed],
        [goal],
        "2026-11-09T01:00:00Z",
    )
    urls = [row["canonical_url"] for row in conn.execute("SELECT canonical_url FROM items")]
    assert "https://example.com/hit" in urls
    assert "https://example.com/miss" not in urls
    log = "\n".join(
        path.read_text(encoding="utf-8") for path in (tmp_path / "logs").glob("poll-*.log")
    )
    assert "Un match de football" in log
    assert "https://example.com/miss" in log
    assert "gate skipped 1" in log
    conn.close()


def test_a_class_term_does_not_open_the_gate(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": "pv_mag_global",
                "name": "Global",
                "url": "https://example.com/g",
                "enabled": True,
            }
        ],
    )
    goal = _pv(conn)
    assert text_hits("The subsidy was raised", goal["qualify_terms"]) is False
    _store_feed_items(
        _config(tmp_path),
        conn,
        SimpleNamespace(id="pv_mag_global"),
        [
            {
                "title": "The subsidy was raised",
                "summary": "",
                "content": "",
                "source_url": "https://example.com/class",
                "canonical_url": "https://example.com/class",
                "published_at": "2026-11-09T00:00:00Z",
            }
        ],
        [goal],
        "2026-11-09T01:00:00Z",
    )
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 0
    stored = {
        "title": "Solar subsidy rises",
        "summary": "",
        "content": "",
        "source_url": "https://example.com/solar",
        "canonical_url": "https://example.com/solar",
        "published_at": "2026-11-09T00:00:00Z",
    }
    _store_feed_items(
        _config(tmp_path),
        conn,
        SimpleNamespace(id="pv_mag_global"),
        [stored],
        [goal],
        "2026-11-09T02:00:00Z",
    )
    item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
    topics = rule_topics_for_goal(conn, goal, stored["title"])
    assert "pv_subsidy" not in topics
    assert topics == []
    conn.close()
    assert item_id


def test_an_existing_item_is_not_deleted_when_the_gate_misses(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    sync_feeds(
        conn,
        [{"id": "pv_mag_it", "name": "IT", "url": "https://example.com/it", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/kept",
            "source_url": "https://example.com/kept",
            "feed_id": "pv_mag_it",
            "title": "Already stored",
            "summary": "",
            "published_at": "2026-11-01T00:00:00Z",
        },
        "2026-11-01T00:00:00Z",
    )
    goal = _pv(conn)
    _store_feed_items(
        _config(tmp_path),
        conn,
        SimpleNamespace(id="pv_mag_it"),
        [
            {
                "title": "Already stored",
                "summary": "no energy word",
                "content": "",
                "source_url": "https://example.com/kept",
                "canonical_url": "https://example.com/kept",
                "published_at": "2026-11-09T00:00:00Z",
            }
        ],
        [goal],
        "2026-11-09T01:00:00Z",
    )
    assert conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone() is not None
    conn.close()


def test_empty_pv_feed_list_cannot_be_enabled(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    goal = get_goal(conn, "pv")
    goal["feed_ids"] = []
    update_goal(conn, goal)
    with pytest.raises(ValueError, match="光储"):
        set_goal_enabled(conn, "pv", True)
    app = AdminApp.__new__(AdminApp)
    with pytest.raises(OverlayError, match="光储"):
        AdminApp._guard_all_feeds(
            app,
            {"id": "pv", "confirm_all_feeds": True},
            enabled=True,
            feed_ids=[],
        )
    assert get_goal(conn, "pv")["enabled"] is False
    assert any(item["id"] == "pv" and item["enabled"] is False for item in list_goals(conn))
    conn.close()
