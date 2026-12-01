import json
from pathlib import Path

from news_board.store import (
    apply_goal_file,
    connect,
    create_goal,
    ensure_ai_task,
    get_goal,
    init_db,
    set_goal_enabled,
    update_goal,
)

ROOT = Path(__file__).parents[1]


def test_ai_task_pauses_others_without_clearing_their_model_flag(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    apply_goal_file(conn, ROOT / "data" / "pilot-goal.json")
    storage = get_goal(conn, "storage")
    storage["read_with_model"] = True
    storage["score_prompt"] = "储能自己的评分"
    update_goal(conn, storage)
    ensure_ai_task(conn, pause_others=True)
    ai = get_goal(conn, "ai")
    storage = get_goal(conn, "storage")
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
    assert storage["name_en"] == "Energy storage"
    assert storage["feed_ids"]
    set_goal_enabled(conn, "storage", True)
    init_db(conn)
    assert get_goal(conn, "ai")["enabled"] is True
    assert get_goal(conn, "storage")["enabled"] is True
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


def test_ai_file_lists_eighteen_feeds():
    payload = json.loads((ROOT / "data" / "ai-goal.json").read_text(encoding="utf-8"))
    assert len(payload["feed_ids"]) == 18
    text = (ROOT / "data" / "source-feeds.yaml").read_text(encoding="utf-8")
    for feed_id in payload["feed_ids"]:
        assert f"id: {feed_id}" in text
