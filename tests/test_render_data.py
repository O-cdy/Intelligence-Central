from datetime import datetime, timedelta, timezone

from news_board.geo import lookup
from news_board.render import build_snapshot, in_default_range, to_snapshot_item


def test_country_code_becomes_continent_and_chinese_name():
    item = to_snapshot_item(
        {
            "country_code": "US",
            "status": "ok",
            "title_zh": "风暴",
            "title_en": "Storm",
            "title": "Storm",
        },
        "Asia/Shanghai",
    )
    assert item["continent"] == "北美洲"
    assert item["country_name"] == "美国"
    assert item["title"] == "Storm"
    assert item["title_zh"] == "风暴"
    assert item["title_en"] == "Storm"
    assert item["body_via"] == ""
    assert item["publisher_state"] == ""
    carried = to_snapshot_item(
        {
            "country_code": "US",
            "status": "ok",
            "title": "Storm",
            "source_url": "https://news.google.com/rss/articles/abc",
            "body_status": "ok",
            "body_via": "article",
            "body_text": "hello",
            "title_via": "rss:title",
            "summary_via": "rss:absent",
            "link_via": "rss:link",
            "published_via": "rss:pubDate",
            "updated_via": "rss:absent",
            "publisher_url": "https://publisher.example/story",
            "publisher_state": "ready",
        },
        "Asia/Shanghai",
    )
    assert carried["body_via"] == "article"
    assert carried["title_via"] == "rss:title"
    assert carried["summary_via"] == "rss:absent"
    assert carried["publisher_url"] == "https://publisher.example/story"
    assert carried["publisher_state"] == "ready"
    assert "canonical_url" not in carried
    assert "text_cohort" not in carried
    assert "text_state" not in carried


def test_known_regions_are_named_and_unknown_codes_stay_unresolved():
    assert lookup("NP")["country_name"] == "尼泊尔"
    assert lookup("JM")["country_name"] == "牙买加"
    assert lookup("TW")["country_name"] == "台湾"
    assert lookup("PA")["country_name"] == "巴拿马"
    union = lookup("EU")
    assert union["country_name"] == "欧盟"
    assert union["continent"] == "欧洲"
    unresolved = lookup("ZZ")
    assert unresolved["country_name"] == "无地点"
    assert unresolved["lat"] is None


def test_missing_country_stays_unresolved():
    item = to_snapshot_item(
        {"country_code": "", "status": "failed", "title": "RSS title"},
        "Asia/Shanghai",
    )
    assert item["continent"] == "无地点"
    assert item["country_name"] == "无地点"
    assert item["title"] == "RSS title"
    assert item["title_zh"] == ""
    assert item["title_en"] == ""
    assert item["summary_zh"] == ""
    assert item["summary_en"] == ""


def test_fetched_body_is_kept_and_a_failed_fetch_is_left_out():
    kept = to_snapshot_item(
        {
            "id": 7,
            "status": "ok",
            "title_zh": "风暴",
            "body_status": "ok",
            "body_text": "全文在这里",
        },
        "Asia/Shanghai",
    )
    assert kept["id"] == 7
    assert kept["body_text"] == "全文在这里"
    dropped = to_snapshot_item(
        {
            "status": "ok",
            "title_zh": "风暴",
            "body_status": "partial",
            "body_text": "不要带上",
        },
        "Asia/Shanghai",
    )
    assert dropped["body_status"] == "partial"
    assert dropped["body_text"] == ""


def test_attributes_pass_through_without_becoming_columns():
    item = to_snapshot_item(
        {
            "status": "ok",
            "title_zh": "洪水",
            "attributes": {"news_type": "预警", "affected": 12, "extra": True},
        },
        "Asia/Shanghai",
    )
    assert item["attributes"] == {"news_type": "预警", "affected": 12, "extra": True}
    assert "news_type" not in item


def test_default_range_hides_old_and_undated_items_but_keeps_them_in_the_snapshot():
    now = datetime(2026, 11, 9, 2, 0, tzinfo=timezone.utc)
    today = "2026-11-09"
    old = (now - timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
    records = [
        {
            "title": "today",
            "published_at": "2026-11-09T01:00:00Z",
            "status": "ok",
            "title_zh": "今天",
        },
        {"title": "old", "published_at": old, "status": "ok", "title_zh": "八天前"},
        {"title": "undated", "status": "ok", "title_zh": "无日期"},
    ]
    snapshot = build_snapshot(
        records,
        generated_at="2026-11-09T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="利好储能",
        recent_days=7,
        page_size=10,
        attribute_filters=["news_type"],
    )
    titles = {item["title_zh"]: item["published_date"] for item in snapshot["items"]}
    assert snapshot["title"] == "新闻日报"
    assert snapshot["flag_label"] == "利好储能"
    assert set(titles) == {"今天", "八天前", "无日期"}
    assert in_default_range(titles["今天"], today, 7)
    assert not in_default_range(titles["八天前"], today, 7)
    assert not in_default_range("", today, 7)


def _window_records():
    return [
        {"title": "today", "published_at": "2026-11-09T01:00:00Z", "status": "ok"},
        {"title": "eight-days", "published_at": "2026-11-01T01:00:00Z", "status": "ok"},
        {"title": "too-old", "published_at": "2026-10-10T01:00:00Z", "status": "ok"},
        {"title": "undated-recent", "status": "ok", "first_seen_at": "2026-11-05T01:00:00Z"},
        {"title": "undated-old", "status": "ok", "first_seen_at": "2026-09-01T01:00:00Z"},
        {"title": "no-stamps", "status": "ok"},
    ]


def _window_snapshot(records, export_days):
    return build_snapshot(
        records,
        generated_at="2026-11-09T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="",
        recent_days=7,
        page_size=10,
        attribute_filters=[],
        export_days=export_days,
    )


def test_export_window_drops_old_records_and_keeps_undated_by_first_seen():
    snapshot = _window_snapshot(_window_records(), 30)
    titles = {item["title"] for item in snapshot["items"]}
    assert titles == {"today", "eight-days", "undated-recent", "no-stamps"}
    assert snapshot["export_days"] == 30


def test_export_window_uses_update_then_first_seen_fallback():
    records = [
        {
            "title": "updated-only",
            "source_updated_at": "2026-11-05T01:00:00Z",
            "status": "ok",
        },
        {
            "title": "published-wins",
            "published_at": "2026-10-01T01:00:00Z",
            "source_updated_at": "2026-11-05T01:00:00Z",
            "status": "ok",
        },
    ]
    snapshot = _window_snapshot(records, 30)
    assert [item["title"] for item in snapshot["items"]] == ["updated-only"]


def test_no_export_days_keeps_every_record():
    snapshot = _window_snapshot(_window_records(), None)
    assert len(snapshot["items"]) == 6
    assert snapshot["export_days"] is None


def test_timeline_keeps_publish_day_and_notes_only_a_later_day():
    same = to_snapshot_item(
        {
            "title": "same day",
            "published_at": "2026-11-17T00:53:51Z",
            "source_updated_at": "2026-11-17T10:00:00Z",
        },
        "Asia/Shanghai",
    )
    assert same["published_date"] == "2026-11-17"
    assert same["published_time"] == "08:53"
    assert same["updated_date"] == ""

    cross = to_snapshot_item(
        {
            "title": "cross",
            "published_at": "2026-11-17T00:00:21Z",
            "source_updated_at": "2026-11-18T00:53:51Z",
        },
        "Asia/Shanghai",
    )
    assert cross["published_date"] == "2026-11-17"
    assert cross["published_time"] == "08:00"
    assert cross["updated_date"] == "2026-11-18"
    assert cross["updated_time"] == "08:53"

    only = to_snapshot_item(
        {"title": "only", "source_updated_at": "2026-11-18T00:53:51Z"},
        "Asia/Shanghai",
    )
    assert only["published_at"] == ""
    assert only["published_date"] == "2026-11-18"
    assert only["published_time"] == "08:53"
    assert only["updated_date"] == ""

    earlier = to_snapshot_item(
        {
            "title": "earlier",
            "published_at": "2026-11-18T00:53:51Z",
            "source_updated_at": "2026-11-17T00:00:21Z",
        },
        "Asia/Shanghai",
    )
    assert earlier["published_date"] == "2026-11-18"
    assert earlier["updated_date"] == ""


def test_snapshot_exports_each_goals_expanded_topics(tmp_path):
    from pathlib import Path

    from news_board.store import (
        active_topics,
        connect,
        create_goal,
        get_goal,
        init_db,
        save_indicator,
        topic_ids_for_goal,
    )

    conn = connect(Path(tmp_path) / "board.sqlite")
    init_db(conn)
    save_indicator(
        conn,
        {
            "id": "berth_hold",
            "vocabulary": "topic",
            "name": "泊位",
            "parent_id": "outage",
            "status": "active",
        },
    )
    create_goal(
        conn,
        {
            "id": "harbor",
            "name": "港口",
            "name_en": "Harbor",
            "topic_ids": ["outage"],
            "read_with_model": True,
        },
    )
    create_goal(conn, {"id": "open", "name": "开放", "name_en": "Open", "topic_ids": []})
    harbor = get_goal(conn, "harbor")
    opened = get_goal(conn, "open")
    harbor_ids = topic_ids_for_goal(conn, harbor)
    open_ids = topic_ids_for_goal(conn, opened)
    assert "outage" in harbor_ids
    assert "berth_hold" in harbor_ids
    assert "ai" not in harbor_ids
    assert open_ids == [topic["id"] for topic in active_topics(conn)]
    assert "ai" in open_ids and "berth_hold" in open_ids
    snapshot = build_snapshot(
        [],
        generated_at="2026-12-12T02:00:00Z",
        timezone="Asia/Shanghai",
        title="新闻日报",
        flag_label="",
        recent_days=7,
        page_size=10,
        attribute_filters=[],
        topic_catalog=active_topics(conn),
        goals=[
            {
                "id": harbor["id"],
                "name": harbor["name"],
                "name_en": harbor["name_en"],
                "read_with_model": True,
                "topic_ids": harbor_ids,
            }
        ],
    )
    exported = {topic["id"] for topic in snapshot["topics"]}
    assert snapshot["goals"][0]["topic_ids"] == harbor_ids
    assert "berth_hold" in exported
    assert "ai" not in exported
    conn.close()
