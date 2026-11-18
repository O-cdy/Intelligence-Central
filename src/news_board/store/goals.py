"""Goal tasks and their readings."""

from __future__ import annotations

import json
import sqlite3

from ..topics import match_title
from .indicators import _descendant_ids, active_tags
from .schema import (
    DEFAULT_GOAL_ID,
    _clean_id,
    _dumps,
    _json_list,
    _parse_terms,
    _read_prompt,
)


def _copy_default_readings(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        INSERT INTO goal_readings(
            goal_id, item_id, status, title_zh, title_en, summary_zh, summary_en,
            score, reason, model, error, analyzed_at
        )
        SELECT ?, item_id, status, title_zh, title_en, summary_zh, summary_en, score, reason,
               COALESCE(model, ''), COALESCE(error, ''), analyzed_at
        FROM analyses
        WHERE status = 'ok'
        """,
        (DEFAULT_GOAL_ID,),
    )
    conn.execute(
        """
        INSERT INTO goal_reading_tags(goal_id, item_id, tag_id)
        SELECT ?, item_tags.item_id, item_tags.tag_id
        FROM item_tags
        JOIN analyses ON analyses.item_id = item_tags.item_id AND analyses.status = 'ok'
        JOIN indicators ON indicators.id = item_tags.tag_id AND indicators.vocabulary = 'topic'
        """,
        (DEFAULT_GOAL_ID,),
    )

def _ensure_default_goal(conn: sqlite3.Connection) -> None:
    found = conn.execute("SELECT id FROM goals WHERE id = ?", (DEFAULT_GOAL_ID,)).fetchone()
    if found is not None:
        return
    conn.execute(
        """
        INSERT INTO goals(
            id, name, enabled, feed_ids, place_ids, topic_ids,
            translate_model, translate_prompt, brief_model, brief_prompt,
            score_model, score_prompt, read_with_model
        ) VALUES (?, '默认任务', 1, '[]', '[]', '[]', '', ?, '', ?, '', ?, 0)
        """,
        (
            DEFAULT_GOAL_ID,
            _read_prompt("translate.md"),
            _read_prompt("brief.md"),
            _read_prompt("score.md"),
        ),
    )
    _copy_default_readings(conn)

def _backfill_rule_readings(conn: sqlite3.Connection, now: str) -> None:
    """Give items without a successful reading a rule card. Successful rows stay."""
    goals = list_goals(conn)
    rows = conn.execute(
        """
        SELECT items.id, items.title, analyses.status AS analysis_status,
               analyses.country_code
        FROM items
        LEFT JOIN analyses ON analyses.item_id = items.id
        """
    ).fetchall()
    for row in rows:
        if row["analysis_status"] == "ok":
            continue
        item_id = int(row["id"])
        country = row["country_code"] or ""
        for goal in goals:
            if reading_status(conn, goal["id"], item_id) == "ok":
                continue
            if not place_matches(conn, goal, country):
                continue
            save_rule_reading(
                conn, goal["id"], item_id, rule_tags_for_goal(conn, goal, row["title"] or ""), now
            )

def goal_model_names(value) -> list[str]:
    if isinstance(value, list):
        raw = value
    else:
        text = str(value or "").strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return [text]
            raw = parsed if isinstance(parsed, list) else [text]
        else:
            return [text]
    names: list[str] = []
    for item in raw:
        name = str(item).strip()
        if name and name not in names:
            names.append(name)
    return names

def _model_text(value) -> str:
    names = goal_model_names(value)
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return json.dumps(names, ensure_ascii=False)

def _goal_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "enabled": bool(row["enabled"]),
        "feed_ids": _json_list(row["feed_ids"]),
        "place_ids": _json_list(row["place_ids"]),
        "topic_ids": _json_list(row["topic_ids"]),
        "translate_model": row["translate_model"],
        "translate_prompt": row["translate_prompt"],
        "brief_model": row["brief_model"],
        "brief_prompt": row["brief_prompt"],
        "score_model": row["score_model"],
        "score_prompt": row["score_prompt"],
        "read_with_model": bool(row["read_with_model"]),
    }

def list_goals(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM goals ORDER BY id").fetchall()
    return [_goal_row(row) for row in rows]

def get_goal(conn: sqlite3.Connection, goal_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
    return None if row is None else _goal_row(row)

def reading_status(conn: sqlite3.Connection, goal_id: str, item_id: int) -> str | None:
    row = conn.execute(
        "SELECT status FROM goal_readings WHERE goal_id = ? AND item_id = ?",
        (goal_id, item_id),
    ).fetchone()
    return None if row is None else row["status"]

def get_reading(conn: sqlite3.Connection, goal_id: str, item_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM goal_readings WHERE goal_id = ? AND item_id = ?",
        (goal_id, item_id),
    ).fetchone()
    if row is None:
        return None
    tags = conn.execute(
        """
        SELECT indicators.id, indicators.name
        FROM goal_reading_tags
        JOIN indicators ON indicators.id = goal_reading_tags.tag_id
        WHERE goal_id = ? AND item_id = ?
        ORDER BY indicators.id
        """,
        (goal_id, item_id),
    ).fetchall()
    return {
        "status": row["status"],
        "title_zh": row["title_zh"] or "",
        "title_en": row["title_en"] or "",
        "summary_zh": row["summary_zh"] or "",
        "summary_en": row["summary_en"] or "",
        "score": row["score"],
            "reason": row["reason"] or "",
            "model": row["model"] or "",
            "error": row["error"] or "",
            "tag_source": row["tag_source"] or "",
            "tags": [{"id": tag["id"], "name": tag["name"]} for tag in tags],
    }

def save_rule_reading(
    conn: sqlite3.Connection, goal_id: str, item_id: int, tag_ids: list[str], now: str
) -> None:
    """Write a rule card. A successful reading is left untouched."""
    if reading_status(conn, goal_id, item_id) == "ok":
        return
    conn.execute(
        """
        INSERT INTO goal_readings(
            goal_id, item_id, status, title_zh, summary_zh, score, reason,
            model, error, analyzed_at, tag_source
        ) VALUES (?, ?, 'rule', NULL, NULL, NULL, NULL, '', '', ?, 'rule')
        ON CONFLICT(goal_id, item_id) DO UPDATE SET
            status = 'rule',
            title_zh = NULL,
            title_en = NULL,
            summary_zh = NULL,
            summary_en = NULL,
            score = NULL,
            reason = NULL,
            model = '',
            error = '',
            analyzed_at = excluded.analyzed_at,
            tag_source = 'rule'
        """,
        (goal_id, item_id, now),
    )
    conn.execute(
        "DELETE FROM goal_reading_tags WHERE goal_id = ? AND item_id = ?",
        (goal_id, item_id),
    )
    for tag_id in tag_ids:
        conn.execute(
            """
            INSERT INTO goal_reading_tags(goal_id, item_id, tag_id)
            VALUES (?, ?, ?)
            """,
            (goal_id, item_id, tag_id),
        )
    conn.commit()

def save_goal_reading(
    conn: sqlite3.Connection, goal_id: str, item_id: int, result: dict, now: str
) -> None:
    if reading_status(conn, goal_id, item_id) == "ok":
        return
    source = "model" if result.get("status") == "ok" else ""
    conn.execute(
        """
        INSERT INTO goal_readings(
            goal_id, item_id, status, title_zh, title_en, summary_zh, summary_en, score, reason,
            model, error, analyzed_at, tag_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(goal_id, item_id) DO UPDATE SET
            status = excluded.status,
            title_zh = excluded.title_zh,
            title_en = excluded.title_en,
            summary_zh = excluded.summary_zh,
            summary_en = excluded.summary_en,
            score = excluded.score,
            reason = excluded.reason,
            model = excluded.model,
            error = excluded.error,
            analyzed_at = excluded.analyzed_at,
            tag_source = CASE
                WHEN excluded.status = 'ok' THEN 'model'
                ELSE goal_readings.tag_source
            END
        """,
        (
            goal_id,
            item_id,
            result.get("status"),
            result.get("title_zh"),
            result.get("title_en"),
            result.get("summary_zh"),
            result.get("summary_en"),
            result.get("score"),
            result.get("reason"),
            result.get("model"),
            result.get("error"),
            now,
            source,
        ),
    )
    if result.get("status") == "ok" and isinstance(result.get("tags"), list):
        conn.execute(
            "DELETE FROM goal_reading_tags WHERE goal_id = ? AND item_id = ?",
            (goal_id, item_id),
        )
        for tag_id in result["tags"]:
            conn.execute(
                """
                INSERT INTO goal_reading_tags(goal_id, item_id, tag_id)
                VALUES (?, ?, ?)
                """,
                (goal_id, item_id, tag_id),
            )
    conn.commit()

def topic_ids_for_goal(conn: sqlite3.Connection, goal: dict) -> list[str]:
    active = [tag["id"] for tag in active_tags(conn)]
    if not goal["topic_ids"]:
        return active
    expanded = _descendant_ids(conn, goal["topic_ids"])
    return [tag_id for tag_id in active if tag_id in expanded]

def rule_tags_for_goal(conn: sqlite3.Connection, goal: dict, title: str) -> list[str]:
    allowed = topic_ids_for_goal(conn, goal)
    if not allowed:
        return []
    marks = ",".join("?" for _ in allowed)
    rows = conn.execute(
        f"""
        SELECT id, terms FROM indicators
        WHERE vocabulary = 'topic' AND status = 'active' AND id IN ({marks})
        """,
        tuple(allowed),
    ).fetchall()
    by_id = {row["id"]: _parse_terms(row["terms"]) for row in rows}
    catalog = [{"id": topic_id, "terms": by_id.get(topic_id, [])} for topic_id in allowed]
    return match_title(title, catalog)

def place_matches(conn: sqlite3.Connection, goal: dict, code: str | None) -> bool:
    if not goal["place_ids"]:
        return True
    if not code:
        return False
    return code in _descendant_ids(conn, goal["place_ids"])

def _save_goal_row(
    conn: sqlite3.Connection, goal_id: str, payload: dict, *, creating: bool
) -> None:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    enabled = 1 if payload.get("enabled", True) else 0
    current = None if creating else get_goal(conn, goal_id)
    if "read_with_model" in payload:
        read_with_model = 1 if payload.get("read_with_model") else 0
    elif current is not None:
        read_with_model = 1 if current["read_with_model"] else 0
    else:
        read_with_model = 0
    fields = (
        name,
        enabled,
        _dumps(_json_list(payload.get("feed_ids"))),
        _dumps(_json_list(payload.get("place_ids"))),
        _dumps(_json_list(payload.get("topic_ids"))),
        _model_text(payload.get("translate_model")),
        str(payload.get("translate_prompt") or "").strip(),
        _model_text(payload.get("brief_model")),
        str(payload.get("brief_prompt") or "").strip(),
        _model_text(payload.get("score_model")),
        str(payload.get("score_prompt") or "").strip(),
        read_with_model,
        goal_id,
    )
    if creating:
        conn.execute(
            """
            INSERT INTO goals(
                name, enabled, feed_ids, place_ids, topic_ids,
                translate_model, translate_prompt, brief_model, brief_prompt,
                score_model, score_prompt, read_with_model, id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            fields,
        )
    else:
        conn.execute(
            """
            UPDATE goals SET
                name = ?, enabled = ?, feed_ids = ?, place_ids = ?, topic_ids = ?,
                translate_model = ?, translate_prompt = ?, brief_model = ?,
                brief_prompt = ?, score_model = ?, score_prompt = ?,
                read_with_model = ?
            WHERE id = ?
            """,
            fields,
        )
    conn.commit()

def create_goal(conn: sqlite3.Connection, payload: dict) -> str:
    raw = str(payload.get("id") or "").strip()
    if raw:
        goal_id = _clean_id(raw)
    else:
        goal_id = "goal-" + str(conn.execute("SELECT COUNT(*) AS n FROM goals").fetchone()["n"] + 1)
    if get_goal(conn, goal_id) is not None:
        raise ValueError("这个编号已经有了")
    _save_goal_row(conn, goal_id, payload, creating=True)
    return goal_id

def update_goal(conn: sqlite3.Connection, payload: dict) -> None:
    goal_id = _clean_id(payload.get("id"))
    if get_goal(conn, goal_id) is None:
        raise ValueError("找不到这个目标任务")
    _save_goal_row(conn, goal_id, payload, creating=False)

def set_goal_enabled(conn: sqlite3.Connection, goal_id: str, enabled: bool) -> None:
    if get_goal(conn, goal_id) is None:
        raise ValueError("找不到这个目标任务")
    conn.execute("UPDATE goals SET enabled = ? WHERE id = ?", (1 if enabled else 0, goal_id))
    conn.commit()

def copy_shared_titles(conn: sqlite3.Connection) -> None:
    """Move an existing default-task translation onto the article. Leave its score."""
    rows = conn.execute(
        """
        SELECT item_id, title_zh, title_en, summary_zh, summary_en, model
        FROM goal_readings
        WHERE goal_id = ? AND status = 'ok' AND title_zh IS NOT NULL AND title_zh != ''
        """,
        (DEFAULT_GOAL_ID,),
    ).fetchall()
    for row in rows:
        current = conn.execute(
            "SELECT title_zh FROM analyses WHERE item_id = ?",
            (row["item_id"],),
        ).fetchone()
        if current is not None and (current["title_zh"] or "").strip():
            continue
        if current is None:
            conn.execute(
                """
                INSERT INTO analyses(
                    item_id, status, country_code, title_zh, title_en, summary_zh,
                    summary_en, attributes, model, analyzed_at
                ) VALUES (?, 'ok', 'UN', ?, ?, ?, ?, '{}', ?, '1970-01-01T00:00:00Z')
                """,
                (
                    row["item_id"],
                    row["title_zh"],
                    row["title_en"],
                    row["summary_zh"],
                    row["summary_en"],
                    row["model"],
                ),
            )
        else:
            conn.execute(
                """
                UPDATE analyses SET
                    status = 'ok',
                    title_zh = ?, title_en = ?, summary_zh = ?, summary_en = ?,
                    model = COALESCE(NULLIF(model, ''), ?)
                WHERE item_id = ?
                """,
                (
                    row["title_zh"],
                    row["title_en"],
                    row["summary_zh"],
                    row["summary_en"],
                    row["model"],
                    row["item_id"],
                ),
            )
    conn.commit()

def apply_goal_file(conn: sqlite3.Connection, path) -> None:
    """Write a listed pilot task and give the default task the same feeds.

    Does not turn the model on. Not called from init_db.
    """
    from pathlib import Path

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    feeds = list(data["feeds"])
    spec = data["storage"]
    goal_id = str(spec["id"])
    if get_goal(conn, goal_id) is None:
        create_goal(
            conn,
            {
                "id": goal_id,
                "name": spec["name"],
                "enabled": True,
                "feed_ids": feeds,
                "place_ids": [],
                "topic_ids": spec["topic_ids"],
                "score_prompt": spec["score_prompt"],
                "read_with_model": False,
            },
        )
    else:
        current = get_goal(conn, goal_id)
        current["name"] = spec["name"]
        current["feed_ids"] = feeds
        current["topic_ids"] = spec["topic_ids"]
        current["score_prompt"] = spec["score_prompt"]
        update_goal(conn, current)
    default = get_goal(conn, DEFAULT_GOAL_ID)
    if default is None:
        raise ValueError("找不到默认任务")
    default["feed_ids"] = feeds
    update_goal(conn, default)

def delete_goal(conn: sqlite3.Connection, goal_id: str) -> None:
    if get_goal(conn, goal_id) is None:
        raise ValueError("找不到这个目标任务")
    if goal_id == DEFAULT_GOAL_ID:
        raise ValueError("默认任务不能删除")
    conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    conn.commit()
