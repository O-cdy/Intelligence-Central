import json
from pathlib import Path

from news_board.store import (
    apply_goal_file,
    connect,
    create_goal,
    ensure_ai_task,
    get_goal,
    init_db,
    rename_goal_id,
    set_goal_enabled,
    update_goal,
)

ROOT = Path(__file__).parents[1]


def test_ai_task_pauses_others_without_clearing_their_model_flag(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    apply_goal_file(conn, ROOT / "data" / "pilot-goal.json")
    storage = get_goal(conn, "disaster")
    storage["read_with_model"] = True
    storage["score_prompt"] = "储能自己的评分"
    update_goal(conn, storage)
    ensure_ai_task(conn, pause_others=True)
    ai = get_goal(conn, "ai")
    storage = get_goal(conn, "disaster")
    default = get_goal(conn, "default")
    assert ai["enabled"] is True
    assert ai["read_with_model"] is True
    assert ai["topic_ids"] == ["ai"]
    assert ai["name_en"] == "AI industry news"
    assert default["name_en"] == "Default task"
    assert len(ai["feed_ids"]) == 18
    assert "ai_openai" in ai["feed_ids"]
    assert default["enabled"] is False
    assert storage["enabled"] is False
    assert storage["read_with_model"] is True
    assert storage["score_prompt"] == "储能自己的评分"
    assert storage["name_en"] == "Disasters and geopolitics"
    assert storage["feed_ids"]
    set_goal_enabled(conn, "disaster", True)
    init_db(conn)
    assert get_goal(conn, "ai")["enabled"] is True
    assert get_goal(conn, "disaster")["enabled"] is True
    assert get_goal(conn, "default")["enabled"] is False
    conn.close()


def test_init_db_does_not_create_the_ai_task(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    assert get_goal(conn, "ai") is None
    conn.close()


def test_blank_goal_name_uses_the_written_side_and_shipped_english_fills_once(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    create_goal(conn, {"id": "custom", "name": "自定任务"})
    create_goal(conn, {"id": "english-only", "name_en": "Only English"})
    try:
        create_goal(conn, {"id": "empty", "name": " ", "name_en": " "})
        raised = False
    except ValueError:
        raised = True
    assert raised
    assert get_goal(conn, "custom")["name_en"] == ""
    assert get_goal(conn, "english-only")["name"] == ""
    create_goal(conn, {"id": "ai", "name": "AI 行业新闻"})
    conn.execute("UPDATE goals SET name_en = '' WHERE id IN ('ai', 'default')")
    conn.execute("UPDATE schema_meta SET version = 10")
    init_db(conn)
    assert get_goal(conn, "ai")["name_en"] == "AI industry news"
    assert get_goal(conn, "default")["name_en"] == "Default task"
    assert get_goal(conn, "custom")["name_en"] == ""
    conn.execute("UPDATE goals SET name_en = '' WHERE id = 'ai'")
    init_db(conn)
    assert get_goal(conn, "ai")["name_en"] == ""
    conn.close()


def test_renaming_the_task_keeps_scores_and_leaves_init_alone(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    create_goal(
        conn,
        {
            "id": "storage",
            "name": "灾害&地缘政治",
            "name_en": "Disasters and geopolitics",
            "score_prompt": "只按这条新闻对储能和供电的影响来打",
            "enabled": True,
        },
    )
    init_db(conn)
    assert get_goal(conn, "storage")["name"] == "灾害&地缘政治"
    conn.execute(
        "INSERT INTO feeds(id, name, url) VALUES ('fx', '源', 'https://example.com/feed')"
    )
    conn.execute(
        """
        INSERT INTO items(
            canonical_url, source_url, feed_id, title, body_status, body_text,
            first_seen_at, updated_at
        ) VALUES (
            'https://example.com/a', 'https://example.com/a', 'fx', 'Pipeline',
            'ok', '正文保留', '2026-12-11T00:00:00Z', '2026-12-11T00:00:00Z'
        )
        """
    )
    item_id = conn.execute("SELECT id FROM items").fetchone()["id"]
    conn.execute(
        """
        INSERT INTO goal_readings(
            goal_id, item_id, status, title_zh, score, reason, analyzed_at
        ) VALUES ('storage', ?, 'ok', '管道', 40, '供电', '2026-12-11T00:00:00Z')
        """,
        (item_id,),
    )
    topic_id = conn.execute(
        "SELECT id FROM indicators WHERE vocabulary = 'topic' LIMIT 1"
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT INTO goal_reading_topics(goal_id, item_id, topic_id)
        VALUES ('storage', ?, ?)
        """,
        (item_id, topic_id),
    )
    conn.commit()
    rename_goal_id(conn, "storage", "disaster")
    assert get_goal(conn, "storage") is None
    moved = get_goal(conn, "disaster")
    assert moved["name"] == "灾害&地缘政治"
    assert moved["name_en"] == "Disasters and geopolitics"
    assert moved["enabled"] is True
    assert moved["score_prompt"] == "只按这条新闻对储能和供电的影响来打"
    reading = conn.execute(
        "SELECT title_zh, score, reason FROM goal_readings WHERE goal_id = 'disaster'"
    ).fetchone()
    assert reading["title_zh"] == "管道"
    assert reading["score"] == 40
    assert reading["reason"] == "供电"
    assert conn.execute(
        "SELECT COUNT(*) FROM goal_readings WHERE goal_id = 'storage'"
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT topic_id FROM goal_reading_topics WHERE goal_id = 'disaster'"
    ).fetchone()["topic_id"] == topic_id
    assert conn.execute("SELECT title, body_text FROM items").fetchone()["body_text"] == "正文保留"
    conn.close()


def test_ai_file_lists_eighteen_feeds():
    payload = json.loads((ROOT / "data" / "ai-goal.json").read_text(encoding="utf-8"))
    assert len(payload["feed_ids"]) == 18
    text = (ROOT / "data" / "source-feeds.yaml").read_text(encoding="utf-8")
    for feed_id in payload["feed_ids"]:
        assert f"id: {feed_id}" in text
