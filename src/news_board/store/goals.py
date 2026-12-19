"""Goal tasks and their readings."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..topics import load_ai_topics, match_title
from .indicators import _descendant_ids, active_topics, retire_indicator, save_indicator
from .schema import (
    DEFAULT_GOAL_ID,
    _clean_id,
    _dumps,
    _json_list,
    _order_tag_rows,
    _parse_terms,
    _read_prompt,
    _repo_root,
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
    legacy = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_tags'"
    ).fetchone()
    if legacy is None:
        return
    conn.execute(
        """
        INSERT INTO goal_reading_topics(goal_id, item_id, topic_id)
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
            id, name, name_en, enabled, feed_ids, place_ids, topic_ids,
            translate_model, translate_prompt, brief_model, brief_prompt,
            score_model, score_prompt, read_with_model
        ) VALUES (?, '默认任务', 'Default task', 1, '[]', '[]', '[]', '', ?, '', ?, '', ?, 0)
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
                conn, goal["id"], item_id, rule_topics_for_goal(conn, goal, row["title"] or ""), now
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
        "name_en": row["name_en"] or "",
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
        "wants_brief": bool(row["wants_brief"]) if "wants_brief" in row.keys() else False,
        "qualify_terms": _json_list(row["qualify_terms"]) if "qualify_terms" in row.keys() else [],
    }


def goal_scores(goal: dict) -> bool:
    """Whether this task spends a score call. The column name is the old one."""
    return bool(goal.get("read_with_model"))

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
        SELECT indicators.id, indicators.name, indicators.parent_id
        FROM goal_reading_topics
        JOIN indicators ON indicators.id = goal_reading_topics.topic_id
        WHERE goal_id = ? AND item_id = ?
        """,
        (goal_id, item_id),
    ).fetchall()
    tags = _order_tag_rows(tags)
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
            "topic_source": row["topic_source"] or "",
            "topics": [{"id": tag["id"], "name": tag["name"]} for tag in tags],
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
            model, error, analyzed_at, topic_source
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
            topic_source = 'rule'
        """,
        (goal_id, item_id, now),
    )
    conn.execute(
        "DELETE FROM goal_reading_topics WHERE goal_id = ? AND item_id = ?",
        (goal_id, item_id),
    )
    for tag_id in expand_topic_ids(conn, tag_ids):
        conn.execute(
            """
            INSERT INTO goal_reading_topics(goal_id, item_id, topic_id)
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
    struct = result.get("score_struct")
    if not isinstance(struct, dict):
        struct = {}
    struct_text = json.dumps(struct, ensure_ascii=False, separators=(",", ":"))
    conn.execute(
        """
        INSERT INTO goal_readings(
            goal_id, item_id, status, title_zh, title_en, summary_zh, summary_en, score, reason,
            model, error, analyzed_at, topic_source, prompt_hash, model_spec_hash, score_basis,
            score_struct
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            topic_source = CASE
                WHEN excluded.status = 'ok' THEN 'model'
                ELSE goal_readings.topic_source
            END,
            prompt_hash = excluded.prompt_hash,
            model_spec_hash = excluded.model_spec_hash,
            score_basis = excluded.score_basis,
            score_struct = excluded.score_struct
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
            result.get("prompt_hash") or "",
            result.get("model_spec_hash") or "",
            result.get("basis") if result.get("basis") in {"happened", "threat", "none"} else "",
            struct_text,
        ),
    )
    if result.get("status") == "ok" and isinstance(result.get("topics"), list):
        conn.execute(
            "DELETE FROM goal_reading_topics WHERE goal_id = ? AND item_id = ?",
            (goal_id, item_id),
        )
        for tag_id in expand_topic_ids(conn, [str(tag_id) for tag_id in result["topics"]]):
            conn.execute(
                """
                INSERT INTO goal_reading_topics(goal_id, item_id, topic_id)
                VALUES (?, ?, ?)
                """,
                (goal_id, item_id, tag_id),
            )
    conn.commit()

def topic_ids_for_goal(conn: sqlite3.Connection, goal: dict) -> list[str]:
    active = [tag["id"] for tag in active_topics(conn)]
    if not goal["topic_ids"]:
        return active
    expanded = _descendant_ids(conn, goal["topic_ids"])
    return [tag_id for tag_id in active if tag_id in expanded]

def rule_topics_for_goal(conn: sqlite3.Connection, goal: dict, title: str) -> list[str]:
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
    return expand_topic_ids(conn, match_title(title, catalog))


def expand_topic_ids(conn: sqlite3.Connection, tag_ids: list[str]) -> list[str]:
    """Keep matched topics and add each active parent, parent before child."""
    ordered: list[str] = []
    seen: set[str] = set()

    def walk(tag_id: str, stack: tuple[str, ...]) -> None:
        if not tag_id or tag_id in stack:
            return
        row = conn.execute(
            """
            SELECT parent_id FROM indicators
            WHERE id = ? AND vocabulary = 'topic' AND status = 'active'
            """,
            (tag_id,),
        ).fetchone()
        if row is None:
            return
        parent = row["parent_id"] or ""
        if parent:
            walk(parent, stack + (tag_id,))
        if tag_id not in seen:
            seen.add(tag_id)
            ordered.append(tag_id)

    for tag_id in tag_ids:
        walk(str(tag_id), ())
    return ordered

_HANDWRITTEN_ENGLISH_NAMES = {
    "默认任务": "Default task",
    "AI 行业新闻": "AI industry news",
    "储能": "Energy storage",
}


def fill_handwritten_goal_names(conn: sqlite3.Connection) -> None:
    """Fill a blank English name for the shipped tasks. Leave other blanks."""
    rows = conn.execute("SELECT id, name, name_en FROM goals").fetchall()
    for row in rows:
        if str(row["name_en"] or "").strip():
            continue
        english = _HANDWRITTEN_ENGLISH_NAMES.get(str(row["name"] or ""))
        if not english:
            continue
        conn.execute("UPDATE goals SET name_en = ? WHERE id = ?", (english, row["id"]))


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
    name_en = str(payload.get("name_en") or "").strip()
    if not name and not name_en:
        raise ValueError("名称不能为空")
    enabled = 1 if payload.get("enabled", True) else 0
    current = None if creating else get_goal(conn, goal_id)
    if "read_with_model" in payload:
        read_with_model = 1 if payload.get("read_with_model") else 0
    elif current is not None:
        read_with_model = 1 if current["read_with_model"] else 0
    else:
        read_with_model = 0
    if "wants_brief" in payload:
        wants_brief = 1 if payload.get("wants_brief") else 0
    elif current is not None:
        wants_brief = 1 if current.get("wants_brief") else 0
    else:
        wants_brief = 0
    if "qualify_terms" in payload:
        qualify_terms = _dumps(_json_list(payload.get("qualify_terms")))
    elif current is not None:
        qualify_terms = _dumps(current.get("qualify_terms") or [])
    else:
        qualify_terms = "[]"
    fields = (
        name,
        name_en,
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
        wants_brief,
        qualify_terms,
        goal_id,
    )
    if creating:
        conn.execute(
            """
            INSERT INTO goals(
                name, name_en, enabled, feed_ids, place_ids, topic_ids,
                translate_model, translate_prompt, brief_model, brief_prompt,
                score_model, score_prompt, read_with_model, wants_brief,
                qualify_terms, id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            fields,
        )
    else:
        conn.execute(
            """
            UPDATE goals SET
                name = ?, name_en = ?, enabled = ?, feed_ids = ?, place_ids = ?, topic_ids = ?,
                translate_model = ?, translate_prompt = ?, brief_model = ?,
                brief_prompt = ?, score_model = ?, score_prompt = ?,
                read_with_model = ?, wants_brief = ?, qualify_terms = ?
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

def _flatten_ai_topics(nodes: list, parent_id: str = "") -> list[dict]:
    rows: list[dict] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        topic_id = str(node.get("id") or "").strip()
        name = str(node.get("name") or "").strip()
        if not topic_id or not name:
            continue
        terms = []
        for item in node.get("terms") or []:
            word = str(item).strip()
            if word and word not in terms:
                terms.append(word)
        rows.append(
            {
                "id": topic_id,
                "name": name,
                "definition": str(node.get("definition") or name).strip(),
                "parent_id": parent_id,
                "terms": terms,
            }
        )
        children = node.get("children") or []
        if isinstance(children, list):
            rows.extend(_flatten_ai_topics(children, topic_id))
    return rows


def apply_ai_topic_tree(conn: sqlite3.Connection) -> None:
    """Write the AI topic tree. A later open does not call this again."""
    payload = load_ai_topics()
    for topic in _flatten_ai_topics(payload["topics"]):
        save_indicator(
            conn,
            {
                "id": topic["id"],
                "vocabulary": "topic",
                "name": topic["name"],
                "definition": topic["definition"],
                "parent_id": topic["parent_id"],
                "terms": topic["terms"],
                "status": "active",
            },
        )
    for topic_id in payload["retire"]:
        if conn.execute("SELECT id FROM indicators WHERE id = ?", (topic_id,)).fetchone():
            retire_indicator(conn, topic_id)


def retag_ai_goal(conn: sqlite3.Connection) -> None:
    """Retag the AI task from titles. Scores and translations stay."""
    goal = get_goal(conn, "ai")
    if goal is None:
        return
    goal["topic_ids"] = ["ai"]
    update_goal(conn, goal)
    rows = conn.execute(
        """
        SELECT goal_readings.item_id, items.title
        FROM goal_readings
        JOIN items ON items.id = goal_readings.item_id
        WHERE goal_readings.goal_id = 'ai'
        """
    ).fetchall()
    for row in rows:
        tags = rule_topics_for_goal(conn, goal, row["title"] or "")
        conn.execute(
            "DELETE FROM goal_reading_topics WHERE goal_id = 'ai' AND item_id = ?",
            (row["item_id"],),
        )
        for tag_id in tags:
            conn.execute(
                """
                INSERT INTO goal_reading_topics(goal_id, item_id, topic_id)
                VALUES ('ai', ?, ?)
                """,
                (row["item_id"], tag_id),
            )
    conn.commit()


def ensure_ai_task(
    conn: sqlite3.Connection, path: Path | None = None, *, pause_others: bool = False
) -> str:
    """Create or refresh the AI task. Not called from init_db.

    An existing score prompt is kept. pause_others only clears the enabled flag
    on the disaster and default tasks.
    """
    source = path or (_repo_root() / "data" / "ai-goal.json")
    payload = json.loads(source.read_text(encoding="utf-8"))
    goal_id = _clean_id(payload.get("id") or "ai")
    current = get_goal(conn, goal_id)
    fields = {
        "id": goal_id,
        "name": str(payload.get("name") or "").strip() or "AI 行业新闻",
        "name_en": str(payload.get("name_en") or "").strip() or "AI industry news",
        "enabled": True,
        "feed_ids": _json_list(payload.get("feed_ids")),
        "place_ids": _json_list(payload.get("place_ids")),
        "topic_ids": _json_list(payload.get("topic_ids")),
        "read_with_model": True,
        "score_prompt": str(payload.get("score_prompt") or "").strip(),
    }
    if current is None:
        fields["wants_brief"] = True
        create_goal(conn, fields)
    else:
        previous = (current.get("score_prompt") or "").strip()
        kept_english = current.get("name_en") or ""
        current.update(fields)
        if previous:
            current["score_prompt"] = previous
        current["name_en"] = kept_english
        update_goal(conn, current)
    if pause_others:
        for other in ("disaster", DEFAULT_GOAL_ID):
            if other != goal_id and get_goal(conn, other) is not None:
                set_goal_enabled(conn, other, False)
    return goal_id


def rename_goal_id(conn: sqlite3.Connection, old: str, new: str) -> None:
    """Move one task id onto the readings that already belong to it.

    Article text, scores, and the score prompt stay where they are. This is
    not run from init_db.
    """
    old_id = _clean_id(old)
    new_id = _clean_id(new)
    if old_id == new_id:
        return
    if get_goal(conn, old_id) is None:
        raise ValueError("找不到这个目标任务")
    if get_goal(conn, new_id) is not None:
        raise ValueError("新的任务 id 已经存在")
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN")
        conn.execute("UPDATE goals SET id = ? WHERE id = ?", (new_id, old_id))
        conn.execute(
            "UPDATE goal_readings SET goal_id = ? WHERE goal_id = ?",
            (new_id, old_id),
        )
        conn.execute(
            "UPDATE goal_reading_topics SET goal_id = ? WHERE goal_id = ?",
            (new_id, old_id),
        )
        conn.execute(
            "UPDATE outlet_sends SET goal_id = ? WHERE goal_id = ?",
            (new_id, old_id),
        )
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            conn.rollback()
            raise RuntimeError("任务 id 迁移后外键不一致")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def set_goal_enabled(conn: sqlite3.Connection, goal_id: str, enabled: bool) -> None:
    goal = get_goal(conn, goal_id)
    if goal is None:
        raise ValueError("找不到这个目标任务")
    if enabled and goal_id == "pv" and not goal["feed_ids"]:
        raise ValueError("光储的源名单为空，不能启用。空名单会让每一轮抓全部启用源。")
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
                "name_en": str(spec.get("name_en") or "").strip(),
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

def sync_pv_catalog(conn: sqlite3.Connection) -> None:
    """Write the PV prompt and the 20 active leaves. Does not touch readings."""
    from ..topics import load_pv_goal, load_pv_topics

    payload = load_pv_topics()
    for topic in _flatten_ai_topics(payload["topics"]):
        save_indicator(
            conn,
            {
                "id": topic["id"],
                "vocabulary": "topic",
                "name": topic["name"],
                "definition": topic["definition"],
                "parent_id": topic["parent_id"],
                "terms": topic["terms"],
                "status": "active",
            },
        )
    for topic_id in payload.get("retire") or []:
        row = conn.execute(
            "SELECT status FROM indicators WHERE id = ?",
            (topic_id,),
        ).fetchone()
        if row is None or row["status"] == "retired":
            continue
        retire_indicator(conn, topic_id)
    spec = load_pv_goal()
    if get_goal(conn, "pv") is None:
        return
    conn.execute(
        "UPDATE goals SET score_prompt = ? WHERE id = ?",
        (str(spec.get("score_prompt") or "").strip(), "pv"),
    )
    conn.commit()


def ensure_pv_goal(conn: sqlite3.Connection) -> None:
    """Add the disabled PV task and its topics. A later open does not reset it."""
    from ..topics import load_pv_goal, load_pv_topics

    for topic in _flatten_ai_topics(load_pv_topics()["topics"]):
        found = conn.execute(
            "SELECT 1 FROM indicators WHERE id = ?",
            (topic["id"],),
        ).fetchone()
        if found is not None:
            continue
        save_indicator(
            conn,
            {
                "id": topic["id"],
                "vocabulary": "topic",
                "name": topic["name"],
                "definition": topic["definition"],
                "parent_id": topic["parent_id"],
                "terms": topic["terms"],
                "status": "active",
            },
        )
    if get_goal(conn, "pv") is not None:
        return
    spec = load_pv_goal()
    create_goal(
        conn,
        {
            "id": "pv",
            "name": spec["name"],
            "name_en": spec.get("name_en") or "",
            "enabled": False,
            "feed_ids": spec.get("feed_ids") or [],
            "place_ids": [],
            "topic_ids": spec.get("topic_ids") or ["pv"],
            "score_prompt": spec.get("score_prompt") or "",
            "read_with_model": True,
            "wants_brief": True,
            "qualify_terms": spec.get("qualify_terms") or [],
        },
    )


def delete_goal(conn: sqlite3.Connection, goal_id: str) -> None:
    if get_goal(conn, goal_id) is None:
        raise ValueError("找不到这个目标任务")
    if goal_id == DEFAULT_GOAL_ID:
        raise ValueError("默认任务不能删除")
    conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    conn.commit()
