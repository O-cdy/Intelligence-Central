import json
from pathlib import Path

from news_board.store import (
    connect,
    ensure_ai_task,
    get_goal,
    get_reading,
    init_db,
    rule_topics_for_goal,
    save_goal_reading,
    sync_feeds,
    upsert_item,
)

NOW = "2026-11-25T00:00:00Z"


def _goal(tmp_path: Path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    ensure_ai_task(conn)
    return conn, get_goal(conn, "ai")


def test_a_specific_title_gets_the_group_and_both_levels(tmp_path: Path):
    conn, goal = _goal(tmp_path)
    assert rule_topics_for_goal(conn, goal, "OpenAI ships a new ChatGPT feature") == [
        "ai",
        "ai_llm",
        "ai_chatgpt",
    ]
    assert rule_topics_for_goal(conn, goal, "Anthropic releases Claude Code") == [
        "ai",
        "ai_llm",
        "ai_claude",
        "ai_agent",
        "ai_coding",
    ]
    assert rule_topics_for_goal(conn, goal, "Storm flood warning") == []
    conn.close()


def test_saving_a_leaf_also_writes_its_parents(tmp_path: Path):
    conn, _goal_row = _goal(tmp_path)
    sync_feeds(
        conn,
        [{"id": "lab", "name": "Lab", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/nvidia",
            "source_url": "https://example.com/nvidia",
            "feed_id": "lab",
            "title": "A chip note",
            "summary": "",
            "published_at": NOW,
        },
        NOW,
    )
    save_goal_reading(
        conn,
        "ai",
        item_id,
        {
            "status": "ok",
            "title_zh": "芯片",
            "title_en": "",
            "summary_zh": "要点",
            "summary_en": "",
            "score": 4,
            "reason": "有新事实",
            "topics": ["ai_nvidia"],
            "model": "test",
            "error": "",
        },
        NOW,
    )
    reading = get_reading(conn, "ai", item_id)
    assert [tag["id"] for tag in reading["topics"]] == ["ai", "ai_compute", "ai_nvidia"]
    assert [tag["name"] for tag in reading["topics"]] == ["AI", "算力", "NVIDIA"]
    conn.close()


def test_upgrade_retags_titles_and_keeps_the_score(tmp_path: Path):
    conn, _goal_row = _goal(tmp_path)
    sync_feeds(
        conn,
        [{"id": "lab", "name": "Lab", "url": "https://example.com/rss", "enabled": True}],
    )
    item_id = upsert_item(
        conn,
        {
            "canonical_url": "https://example.com/chat",
            "source_url": "https://example.com/chat",
            "feed_id": "lab",
            "title": "OpenAI ships a new ChatGPT feature",
            "summary": "",
            "published_at": NOW,
        },
        NOW,
    )
    save_goal_reading(
        conn,
        "ai",
        item_id,
        {
            "status": "ok",
            "title_zh": "中文标题",
            "title_en": "English",
            "summary_zh": "要点",
            "summary_en": "",
            "score": 4,
            "reason": "有新事实",
            "topics": ["ai_funding"],
            "model": "test",
            "error": "",
        },
        NOW,
    )
    conn.execute("UPDATE schema_meta SET version = 9")
    init_db(conn)
    reading = get_reading(conn, "ai", item_id)
    assert reading["score"] == 80
    assert reading["title_zh"] == "中文标题"
    assert [tag["id"] for tag in reading["topics"]] == ["ai", "ai_llm", "ai_chatgpt"]
    version = conn.execute("SELECT version FROM schema_meta").fetchone()["version"]
    assert version == 15
    conn.close()


def test_a_later_open_does_not_overwrite_edited_terms(tmp_path: Path):
    conn, _goal_row = _goal(tmp_path)
    conn.execute(
        "UPDATE indicators SET terms = ? WHERE id = 'ai_chatgpt'",
        (json.dumps(["only-this"], ensure_ascii=False),),
    )
    init_db(conn)
    row = conn.execute("SELECT terms FROM indicators WHERE id = 'ai_chatgpt'").fetchone()
    assert json.loads(row["terms"]) == ["only-this"]
    conn.close()
