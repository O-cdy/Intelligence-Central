"""Turn already-loaded records into a board snapshot and HTML."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .geo import lookup
from .topics import topic_name_en

KNOWN_ATTRIBUTE_KEYS = ("news_type", "province", "city", "district")


def shanghai_date(value: datetime, timezone: str) -> str:
    return value.astimezone(ZoneInfo(timezone)).date().isoformat()


def in_default_range(published_date: str | None, today: str, recent_days: int) -> bool:
    if not published_date:
        return False
    start = date.fromisoformat(today) - timedelta(days=max(recent_days, 1) - 1)
    current = date.fromisoformat(published_date)
    return start <= current <= date.fromisoformat(today)


def _snap_topic(topic: dict) -> dict | None:
    if not isinstance(topic, dict) or not topic.get("id") or not topic.get("name"):
        return None
    row = {"id": str(topic["id"]), "name": str(topic["name"])}
    name_en = str(topic.get("name_en") or "").strip() or topic_name_en(row["id"])
    if name_en:
        row["name_en"] = name_en
    return row


def _attributes(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    return {str(key): value for key, value in raw.items()}


def _local_clock(value: str | None, timezone: str) -> tuple[datetime | None, str, str]:
    if not value:
        return None, "", ""
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    local = moment.astimezone(ZoneInfo(timezone))
    return local, local.date().isoformat(), local.strftime("%H:%M")


def to_snapshot_item(record: dict, timezone: str) -> dict:
    published_at = record.get("published_at") or None
    published_moment, published_date, published_time = _local_clock(published_at, timezone)
    updated_moment, updated_date, updated_time = _local_clock(
        record.get("source_updated_at") or None, timezone
    )
    if not published_date:
        published_date, published_time = updated_date, updated_time
        updated_date, updated_time = "", ""
    elif not (
        published_moment
        and updated_moment
        and updated_moment > published_moment
        and updated_date != published_date
    ):
        updated_date, updated_time = "", ""
    place = lookup(record.get("country_code"))
    if record.get("place_name"):
        place["country_name"] = record["place_name"]
    if record.get("place_continent"):
        place["continent"] = record["place_continent"]
    if record.get("place_lat") is not None:
        place["lat"] = record["place_lat"]
    if record.get("place_lon") is not None:
        place["lon"] = record["place_lon"]
    status = record.get("status") or "unconfigured"
    translated = status == "ok"
    body_status = record.get("body_status") or "missing"
    body_text = record.get("body_text") or ""
    if body_status != "ok":
        body_text = ""
    return {
        "title": record.get("title") or "",
        "title_zh": record.get("title_zh") or "" if translated else "",
        "title_en": record.get("title_en") or "" if translated else "",
        "summary": record.get("summary") or "",
        "summary_zh": record.get("summary_zh") or "" if translated else "",
        "summary_en": record.get("summary_en") or "" if translated else "",
        "brief_grade": (record.get("brief_grade") or "") if translated else "",
        "country_code": record.get("country_code") or "",
        "continent": place["continent"],
        "country_name": place["country_name"],
        "lat": place["lat"],
        "lon": place["lon"],
        "score": record.get("score"),
        "reason": record.get("reason") or "",
        "storage_positive": bool(record.get("storage_positive")),
        "source_name": record.get("source_name") or "",
        "feed_id": record.get("feed_id") or "",
        "published_at": published_at or "",
        "published_date": published_date or "",
        "published_time": published_time,
        "updated_date": updated_date,
        "updated_time": updated_time,
        "id": record.get("id"),
        "source_url": record.get("source_url") or "",
        "status": status,
        "body_status": body_status,
        "body_via": record.get("body_via") or "",
        "title_via": record.get("title_via") or "",
        "summary_via": record.get("summary_via") or "",
        "link_via": record.get("link_via") or "",
        "published_via": record.get("published_via") or "",
        "updated_via": record.get("updated_via") or "",
        "publisher_url": record.get("publisher_url") or "",
        "publisher_state": record.get("publisher_state") or "",
        "body_text": body_text,
        "body_zh": (record.get("body_zh") or "") if translated else "",
        "attributes": _attributes(record.get("attributes")),
        "topics": [
            row
            for topic in (record.get("topics") or [])
            if (row := _snap_topic(topic))
        ],
        "readings": {
            str(goal_id): {
                "status": reading.get("status") or "",
                "title_zh": reading.get("title_zh") or "",
                "title_en": reading.get("title_en") or "",
                "summary_zh": reading.get("summary_zh") or "",
                "summary_en": reading.get("summary_en") or "",
                "score": reading.get("score"),
                "reason": reading.get("reason") or "",
                "topic_source": reading.get("topic_source") or "",
                "error": reading.get("error") or "",
                "topics": [
                    row
                    for topic in (reading.get("topics") or [])
                    if (row := _snap_topic(topic))
                ],
            }
            for goal_id, reading in (record.get("readings") or {}).items()
            if isinstance(reading, dict)
        },
        "first_seen_at": record.get("first_seen_at") or "",
    }


def build_snapshot(
    records: list[dict],
    *,
    generated_at: str,
    timezone: str,
    title: str,
    flag_label: str,
    recent_days: int,
    page_size: int,
    attribute_filters: list[str],
    failed_feeds: list[dict] | None = None,
    topic_catalog: list[dict] | None = None,
    goals: list[dict] | None = None,
    goal_id: str = "",
    export_days: int | None = None,
) -> dict:
    today = shanghai_date(datetime.fromisoformat(generated_at.replace("Z", "+00:00")), timezone)
    if export_days is not None:
        start = date.fromisoformat(today) - timedelta(days=max(export_days, 1) - 1)
        kept = []
        for record in records:
            stamp = (
                record.get("published_at")
                or record.get("source_updated_at")
                or record.get("first_seen_at")
            )
            if not stamp:
                kept.append(record)
                continue
            _, day, _ = _local_clock(stamp, timezone)
            if day and date.fromisoformat(day) >= start:
                kept.append(record)
        records = kept
    items = [to_snapshot_item(record, timezone) for record in records]
    catalog = [
        {
            "id": str(topic["id"]),
            "name": str(topic["name"]),
            "name_en": str(topic.get("name_en") or "").strip() or topic_name_en(str(topic["id"])),
            "parent_id": str(topic.get("parent_id") or ""),
        }
        for topic in (topic_catalog or [])
        if topic.get("id") and topic.get("name")
    ]
    used: set[str] = set()
    for item in items:
        for topic in item.get("topics") or []:
            used.add(str(topic["id"]))
        for reading in (item.get("readings") or {}).values():
            for topic in reading.get("topics") or []:
                used.add(str(topic["id"]))
    for goal in goals or []:
        for topic_id in goal.get("topic_ids") or []:
            used.add(str(topic_id))
    parents = {row["id"]: row["parent_id"] for row in catalog}
    pending = list(used)
    while pending:
        topic_id = pending.pop()
        parent = parents.get(topic_id) or ""
        if parent and parent not in used:
            used.add(parent)
            pending.append(parent)
    catalog = [row for row in catalog if row["id"] in used]
    return {
        "title": title,
        "flag_label": flag_label,
        "generated_at": generated_at,
        "today": today,
        "legacy_min_until": "2027-02-24",
        "recent_days": recent_days,
        "export_days": export_days,
        "page_size": page_size,
        "attribute_filters": list(attribute_filters),
        "known_attribute_keys": list(KNOWN_ATTRIBUTE_KEYS),
        "topics": catalog,
        "failed_feeds": failed_feeds or [],
        "goals": [
            {
                "id": str(goal["id"]),
                "name": str(goal.get("name") or ""),
                "name_en": str(goal.get("name_en") or ""),
                "read_with_model": bool(goal.get("read_with_model")),
                "topic_ids": [str(topic_id) for topic_id in (goal.get("topic_ids") or [])],
            }
            for goal in (goals or [])
            if goal.get("id") and (goal.get("name") or goal.get("name_en"))
        ],
        "goal_id": goal_id,
        "items": items,
    }


def _world_map() -> str:
    path = Path(__file__).resolve().parents[2] / "data" / "world-map.json"
    if not path.is_file():
        raise ValueError("world map is missing")
    return path.read_text(encoding="utf-8").replace("<", "\\u003c")


def _changelog() -> str:
    from .changelog import load_changelog

    releases = load_changelog()
    return json.dumps(releases, ensure_ascii=False).replace("<", "\\u003c")


def _product_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _inline_shared(html: str) -> str:
    vendor = _product_root() / "vendor" / "oh"
    css_path = vendor / "oh-shared.css"
    iife_path = vendor / "oh-shared.iife.js"
    if "__OH_CSS__" not in html or "__OH_IIFE__" not in html:
        raise ValueError("board template is missing shared UI placeholders")
    if not css_path.is_file() or not iife_path.is_file():
        raise FileNotFoundError("vendor/oh static assets are missing")
    html = html.replace("__OH_CSS__", css_path.read_text(encoding="utf-8"))
    return html.replace("__OH_IIFE__", iife_path.read_text(encoding="utf-8"))


def render_html(snapshot: dict, template: str) -> str:
    payload = json.dumps(snapshot, ensure_ascii=False).replace("<", "\\u003c")
    if "__BOARD_DATA__" not in template:
        raise ValueError("board template is missing __BOARD_DATA__")
    if "__WORLD_MAP__" not in template:
        raise ValueError("board template is missing __WORLD_MAP__")
    if "__CHANGELOG__" not in template:
        raise ValueError("board template is missing __CHANGELOG__")
    html = _inline_shared(template)
    html = html.replace("__BOARD_DATA__", payload)
    html = html.replace("__WORLD_MAP__", _world_map())
    return html.replace("__CHANGELOG__", _changelog())


def write_board(snapshot: dict, template: str, board_path: Path, data_path: Path) -> None:
    board_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    board_path.write_text(render_html(snapshot, template), encoding="utf-8")
