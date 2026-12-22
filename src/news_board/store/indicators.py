"""Place and topic indicators."""

from __future__ import annotations

import json
import sqlite3

from ..topics import VOCAB_VERSION, topic_name_en
from .schema import _clean_id, _parse_terms


def active_topics(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, name, definition, parent_id
        FROM indicators
        WHERE vocabulary = 'topic' AND status = 'active'
        ORDER BY id
        """
    ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "name_en": topic_name_en(row["id"]),
            "definition": row["definition"],
            "parent_id": row["parent_id"] or "",
            "vocab_version": VOCAB_VERSION,
        }
        for row in rows
    ]

def _hit_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in conn.execute(
        """
        SELECT topic_id AS id, COUNT(DISTINCT item_id) AS n
        FROM goal_reading_topics
        GROUP BY topic_id
        """
    ):
        counts[str(row["id"])] = int(row["n"] or 0)
    for row in conn.execute(
        """
        SELECT country_code AS id, COUNT(*) AS n
        FROM analyses
        WHERE country_code IS NOT NULL AND country_code != ''
        GROUP BY country_code
        """
    ):
        counts[str(row["id"])] = int(row["n"] or 0)
    return counts


def _task_ref_counts(conn: sqlite3.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in conn.execute("SELECT place_ids, topic_ids FROM goals"):
        seen: set[str] = set()
        for raw in (row["place_ids"], row["topic_ids"]):
            try:
                values = json.loads(raw or "[]")
            except json.JSONDecodeError:
                values = []
            if not isinstance(values, list):
                continue
            for item in values:
                key = str(item or "").strip()
                if key:
                    seen.add(key)
        for key in seen:
            counts[key] = counts.get(key, 0) + 1
    return counts


def list_indicators(conn: sqlite3.Connection, vocabulary: str | None = None) -> list[dict]:
    if vocabulary:
        rows = conn.execute(
            """
            SELECT * FROM indicators
            WHERE vocabulary = ?
            ORDER BY vocabulary, id
            """,
            (vocabulary,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM indicators ORDER BY vocabulary, id").fetchall()
    hits = _hit_counts(conn)
    refs = _task_ref_counts(conn)
    return [
        {
            "id": row["id"],
            "vocabulary": row["vocabulary"],
            "name": row["name"],
            "name_en": topic_name_en(row["id"]) if row["vocabulary"] == "topic" else "",
            "definition": row["definition"],
            "parent_id": row["parent_id"] or "",
            "status": row["status"],
            "kind": row["kind"],
            "continent": row["continent"],
            "lat": row["lat"],
            "lon": row["lon"],
            "terms": _parse_terms(row["terms"]) if row["vocabulary"] == "topic" else [],
            "hit_count": hits.get(str(row["id"]), 0),
            "task_count": refs.get(str(row["id"]), 0),
        }
        for row in rows
    ]

def _indicator(conn: sqlite3.Connection, indicator_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM indicators WHERE id = ?", (indicator_id,)).fetchone()

def _descendant_ids(conn: sqlite3.Connection, root_ids: list[str]) -> set[str]:
    found = set(root_ids)
    pending = list(root_ids)
    while pending:
        current = pending.pop()
        children = conn.execute(
            "SELECT id FROM indicators WHERE parent_id = ?",
            (current,),
        ).fetchall()
        for row in children:
            if row["id"] in found:
                continue
            found.add(row["id"])
            pending.append(row["id"])
    return found

def save_indicator(conn: sqlite3.Connection, payload: dict) -> None:
    indicator_id = _clean_id(payload.get("id"))
    vocabulary = str(payload.get("vocabulary") or "")
    if vocabulary not in {"place", "topic"}:
        raise ValueError("词表无效")
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    definition = str(payload.get("definition") or "").strip()
    kind = str(payload.get("kind") or "").strip()
    status = str(payload.get("status") or "active")
    if status not in {"active", "retired"}:
        raise ValueError("状态无效")
    parent_id = str(payload.get("parent_id") or "").strip() or None
    if parent_id == indicator_id:
        raise ValueError("上级不能是自己")
    if parent_id:
        parent = _indicator(conn, parent_id)
        if parent is None or parent["vocabulary"] != vocabulary:
            raise ValueError("上级必须属于同一套指标")
        if parent_id in _descendant_ids(conn, [indicator_id]):
            raise ValueError("上级不能是自己的下级")
    existing = _indicator(conn, indicator_id)
    if existing is not None and existing["vocabulary"] != vocabulary:
        raise ValueError("这个编号已经用在另一套指标里")
    continent = str(payload.get("continent") or (existing["continent"] if existing else "") or "")
    lat = existing["lat"] if existing else None
    lon = existing["lon"] if existing else None
    if vocabulary == "topic" and "terms" in payload:
        terms = json.dumps(_parse_terms(payload.get("terms")), ensure_ascii=False)
    elif existing is not None and vocabulary == "topic":
        terms = existing["terms"] or "[]"
    else:
        terms = "[]"
    if existing is None:
        conn.execute(
            """
            INSERT INTO indicators(
                id, vocabulary, name, definition, parent_id, status, kind,
                continent, lat, lon, terms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                indicator_id,
                vocabulary,
                name,
                definition,
                parent_id,
                status,
                kind,
                continent,
                lat,
                lon,
                terms,
            ),
        )
    else:
        conn.execute(
            """
            UPDATE indicators
            SET name = ?, definition = ?, parent_id = ?, status = ?, kind = ?, terms = ?
            WHERE id = ?
            """,
            (
                name,
                definition,
                parent_id,
                status,
                kind or existing["kind"],
                terms,
                indicator_id,
            ),
        )
    conn.commit()

def retire_indicator(conn: sqlite3.Connection, indicator_id: str) -> None:
    if _indicator(conn, indicator_id) is None:
        raise ValueError("找不到这个指标")
    conn.execute("UPDATE indicators SET status = 'retired' WHERE id = ?", (indicator_id,))
    conn.commit()

def delete_indicator(conn: sqlite3.Connection, indicator_id: str) -> None:
    row = _indicator(conn, indicator_id)
    if row is None:
        raise ValueError("找不到这个指标")
    child = conn.execute(
        "SELECT id FROM indicators WHERE parent_id = ? LIMIT 1",
        (indicator_id,),
    ).fetchone()
    if child is not None:
        raise ValueError("还有下级，只能停用")
    used = conn.execute(
        "SELECT 1 FROM goal_reading_topics WHERE topic_id = ? LIMIT 1",
        (indicator_id,),
    ).fetchone()
    if used is not None:
        raise ValueError("已经有解读在用，只能停用")
    if row["vocabulary"] == "place":
        placed = conn.execute(
            "SELECT 1 FROM analyses WHERE country_code = ? LIMIT 1",
            (indicator_id,),
        ).fetchone()
        if placed is not None:
            raise ValueError("已经有新闻用这个地点，只能停用")
    conn.execute("DELETE FROM indicators WHERE id = ?", (indicator_id,))
    conn.commit()
