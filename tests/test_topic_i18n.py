from news_board.render import build_snapshot
from news_board.topics import load_ai_topics, load_pv_topics, topic_name_en


def _walk(nodes):
    for node in nodes or []:
        yield node
        yield from _walk(node.get("children") or [])


def test_topic_files_carry_english_names():
    for payload in (load_ai_topics(), load_pv_topics()):
        rows = list(_walk(payload["topics"]))
        assert rows
        missing = [row["id"] for row in rows if not str(row.get("name_en") or "").strip()]
        assert missing == []


def test_event_topics_have_english_names():
    assert topic_name_en("outage") == "Outage"
    assert topic_name_en("supply_risk") == "Supply risk"
    assert topic_name_en("ai_qwen") == "Qwen"
    assert topic_name_en("pv") == "Solar and storage"


def test_admin_indicator_topics_expose_english_names(tmp_path):
    from news_board.store.indicators import list_indicators
    from news_board.store.schema import connect, init_db

    conn = connect(tmp_path / "board.sqlite")
    try:
        init_db(conn)
        rows = {row["id"]: row for row in list_indicators(conn)}
    finally:
        conn.close()
    topic = next(row for row in rows.values() if row["vocabulary"] == "topic")
    assert topic["name_en"]
    place = next(row for row in rows.values() if row["vocabulary"] == "place")
    assert place["name_en"] == ""


def test_snapshot_topics_keep_structured_english_names():
    snapshot = build_snapshot(
        [
            {
                "title": "Outage",
                "status": "ok",
                "published_at": "2026-11-09T01:00:00Z",
                "id": 7,
                "topics": [{"id": "outage", "name": "停电"}],
            }
        ],
        generated_at="2026-11-09T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="",
        recent_days=7,
        page_size=10,
        attribute_filters=[],
        topic_catalog=[{"id": "outage", "name": "停电", "parent_id": ""}],
    )
    assert snapshot["topics"][0]["name_en"] == "Outage"
    assert snapshot["items"][0]["topics"][0]["name_en"] == "Outage"
