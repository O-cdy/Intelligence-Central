"""SQLite reads and writes. Does not parse RSS, HTML, or model text."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .tags import SEED_TAGS, VOCAB_VERSION

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    version INTEGER PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS feeds (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    canonical_url TEXT NOT NULL UNIQUE,
    source_url TEXT NOT NULL,
    feed_id TEXT NOT NULL REFERENCES feeds(id),
    title TEXT NOT NULL,
    summary TEXT,
    published_at TEXT,
    body_status TEXT NOT NULL,
    body_text TEXT,
    first_seen_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_feed_published ON items(feed_id, published_at);
CREATE TABLE IF NOT EXISTS analyses (
    item_id INTEGER PRIMARY KEY REFERENCES items(id),
    status TEXT NOT NULL,
    country_code TEXT,
    title_zh TEXT,
    summary_zh TEXT,
    score INTEGER,
    reason TEXT,
    storage_positive INTEGER,
    attributes TEXT NOT NULL DEFAULT '{}',
    model TEXT,
    error TEXT,
    analyzed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS poll_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    task_id TEXT NOT NULL DEFAULT '',
    trigger TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS task_fires (
    task_id TEXT NOT NULL,
    slot TEXT NOT NULL,
    started_at TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (task_id, slot)
);
CREATE TABLE IF NOT EXISTS poll_run_feeds (
    run_id INTEGER NOT NULL REFERENCES poll_runs(id),
    feed_id TEXT NOT NULL REFERENCES feeds(id),
    status TEXT NOT NULL,
    error TEXT,
    item_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, feed_id)
);
CREATE TABLE IF NOT EXISTS tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    definition TEXT NOT NULL,
    status TEXT NOT NULL,
    vocab_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS item_tags (
    item_id INTEGER NOT NULL REFERENCES items(id),
    tag_id TEXT NOT NULL REFERENCES tags(id),
    vocab_version INTEGER NOT NULL,
    PRIMARY KEY (item_id, tag_id)
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _stored_version(conn: sqlite3.Connection) -> int | None:
    found = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_meta'"
    ).fetchone()
    if found is None:
        return None
    row = conn.execute("SELECT version FROM schema_meta").fetchone()
    if row is None:
        return None
    return int(row["version"])


def _ensure_run_v2(conn: sqlite3.Connection) -> None:
    names = {row["name"] for row in conn.execute("PRAGMA table_info(poll_runs)")}
    if "task_id" not in names:
        conn.execute("ALTER TABLE poll_runs ADD COLUMN task_id TEXT NOT NULL DEFAULT ''")
    if "trigger" not in names:
        conn.execute("ALTER TABLE poll_runs ADD COLUMN trigger TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS task_fires (
            task_id TEXT NOT NULL,
            slot TEXT NOT NULL,
            started_at TEXT NOT NULL,
            status TEXT NOT NULL,
            error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (task_id, slot)
        )
        """
    )


def _seed_tags(conn: sqlite3.Connection) -> None:
    for tag in SEED_TAGS:
        conn.execute(
            """
            INSERT INTO tags(id, name, definition, status, vocab_version)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (tag["id"], tag["name"], tag["definition"], tag["status"], VOCAB_VERSION),
        )


def init_db(conn: sqlite3.Connection) -> None:
    version = _stored_version(conn)
    if version not in (None, 1, 2, 3):
        raise RuntimeError(f"unsupported schema version: {version}")
    conn.executescript(SCHEMA)
    _ensure_run_v2(conn)
    _seed_tags(conn)
    if version is None:
        conn.execute("INSERT INTO schema_meta(version) VALUES (3)")
    elif version < 3:
        conn.execute("UPDATE schema_meta SET version = 3")
    conn.commit()


def active_tags(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, name, definition, vocab_version
        FROM tags
        WHERE status = 'active'
        ORDER BY id
        """
    ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "definition": row["definition"],
            "vocab_version": int(row["vocab_version"]),
        }
        for row in rows
    ]


def sync_feeds(conn: sqlite3.Connection, feeds: list[dict]) -> None:
    ids = []
    for feed in feeds:
        conn.execute(
            """
            INSERT INTO feeds(id, name, url, enabled) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name, url = excluded.url, enabled = excluded.enabled
            """,
            (feed["id"], feed["name"], feed["url"], 1 if feed["enabled"] else 0),
        )
        ids.append(feed["id"])
    if ids:
        marks = ",".join("?" for _ in ids)
        conn.execute(f"UPDATE feeds SET enabled = 0 WHERE id NOT IN ({marks})", ids)
    else:
        conn.execute("UPDATE feeds SET enabled = 0")
    conn.commit()


def upsert_item(conn: sqlite3.Connection, item: dict, now: str) -> int:
    row = conn.execute(
        "SELECT id FROM items WHERE canonical_url = ?",
        (item["canonical_url"],),
    ).fetchone()
    if row:
        conn.execute(
            """
            UPDATE items
            SET source_url = ?, feed_id = ?, title = ?, summary = ?,
                published_at = COALESCE(?, published_at), updated_at = ?
            WHERE id = ?
            """,
            (
                item["source_url"],
                item["feed_id"],
                item["title"],
                item.get("summary") or "",
                item.get("published_at"),
                now,
                row["id"],
            ),
        )
        conn.commit()
        return row["id"]
    cur = conn.execute(
        """
        INSERT INTO items(
            canonical_url, source_url, feed_id, title, summary, published_at,
            body_status, body_text, first_seen_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'missing', NULL, ?, ?)
        """,
        (
            item["canonical_url"],
            item["source_url"],
            item["feed_id"],
            item["title"],
            item.get("summary") or "",
            item.get("published_at"),
            now,
            now,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def save_body(conn: sqlite3.Connection, item_id: int, status: str, text: str, now: str) -> None:
    conn.execute(
        "UPDATE items SET body_status = ?, body_text = ?, updated_at = ? WHERE id = ?",
        (status, text, now, item_id),
    )
    conn.commit()


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    return conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()


def analysis_status(conn: sqlite3.Connection, item_id: int) -> str | None:
    row = conn.execute("SELECT status FROM analyses WHERE item_id = ?", (item_id,)).fetchone()
    return None if row is None else row["status"]


def _flag(value):
    if value is None:
        return None
    return int(bool(value))


def save_analysis(conn: sqlite3.Connection, item_id: int, result: dict, now: str) -> bool:
    current = analysis_status(conn, item_id)
    if current == "ok":
        return False
    attributes = result.get("attributes") if isinstance(result.get("attributes"), dict) else {}
    payload = (
        result.get("status"),
        result.get("country_code"),
        result.get("title_zh"),
        result.get("summary_zh"),
        result.get("score"),
        result.get("reason"),
        _flag(result.get("storage_positive")),
        json.dumps(attributes, ensure_ascii=False),
        result.get("model"),
        result.get("error"),
        now,
        item_id,
    )
    conn.execute(
        """
        INSERT INTO analyses(
            status, country_code, title_zh, summary_zh, score, reason,
            storage_positive, attributes, model, error, analyzed_at, item_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(item_id) DO UPDATE SET
            status = excluded.status,
            country_code = excluded.country_code,
            title_zh = excluded.title_zh,
            summary_zh = excluded.summary_zh,
            score = excluded.score,
            reason = excluded.reason,
            storage_positive = excluded.storage_positive,
            attributes = excluded.attributes,
            model = excluded.model,
            error = excluded.error,
            analyzed_at = excluded.analyzed_at
        """,
        payload,
    )
    if result.get("status") == "ok" and isinstance(result.get("tags"), list):
        conn.execute("DELETE FROM item_tags WHERE item_id = ?", (item_id,))
        for tag_id in result["tags"]:
            conn.execute(
                """
                INSERT INTO item_tags(item_id, tag_id, vocab_version)
                VALUES (?, ?, ?)
                """,
                (item_id, tag_id, VOCAB_VERSION),
            )
    conn.commit()
    return True


def start_run(
    conn: sqlite3.Connection,
    now: str,
    *,
    task_id: str = "",
    trigger: str = "",
) -> int:
    cur = conn.execute(
        """
        INSERT INTO poll_runs(started_at, status, task_id, trigger)
        VALUES (?, 'running', ?, ?)
        """,
        (now, task_id, trigger),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_run(conn: sqlite3.Connection, run_id: int, status: str, now: str) -> None:
    conn.execute(
        "UPDATE poll_runs SET status = ?, finished_at = ? WHERE id = ?",
        (status, now, run_id),
    )
    conn.commit()


def has_fire(conn: sqlite3.Connection, task_id: str, slot: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM task_fires WHERE task_id = ? AND slot = ?",
        (task_id, slot),
    ).fetchone()
    return row is not None


def begin_fire(conn: sqlite3.Connection, task_id: str, slot: str, now: str) -> None:
    conn.execute(
        """
        INSERT INTO task_fires(task_id, slot, started_at, status, error)
        VALUES (?, ?, ?, 'running', '')
        ON CONFLICT(task_id, slot) DO NOTHING
        """,
        (task_id, slot, now),
    )
    conn.commit()


def finish_fire(
    conn: sqlite3.Connection,
    task_id: str,
    slot: str,
    status: str,
    error: str,
) -> None:
    conn.execute(
        """
        UPDATE task_fires SET status = ?, error = ?
        WHERE task_id = ? AND slot = ?
        """,
        (status, error, task_id, slot),
    )
    conn.commit()


def latest_fire_statuses(conn: sqlite3.Connection, task_ids: list[str]) -> dict[str, str]:
    """Newest task_fires status for each id. Ids with no row are omitted."""
    if not task_ids:
        return {}
    marks = ",".join("?" for _ in task_ids)
    rows = conn.execute(
        f"""
        SELECT task_id, status
        FROM task_fires
        WHERE task_id IN ({marks})
        ORDER BY started_at DESC, slot DESC
        """,
        tuple(task_ids),
    ).fetchall()
    found: dict[str, str] = {}
    for row in rows:
        found.setdefault(str(row["task_id"]), str(row["status"]))
    return found


def list_recent_runs(conn: sqlite3.Connection, limit: int = 8) -> list[dict]:
    runs = conn.execute(
        """
        SELECT id, started_at, finished_at, status, task_id, trigger
        FROM poll_runs
        ORDER BY started_at DESC, id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    grouped: dict[int, list[dict]] = {int(row["id"]): [] for row in runs}
    if grouped:
        marks = ",".join("?" for _ in grouped)
        feed_rows = conn.execute(
            f"""
            SELECT run_id, feed_id, status, error, item_count
            FROM poll_run_feeds
            WHERE run_id IN ({marks})
            ORDER BY feed_id
            """,
            tuple(grouped),
        ).fetchall()
        for feed in feed_rows:
            grouped[int(feed["run_id"])].append(
                {
                    "feed_id": feed["feed_id"],
                    "status": feed["status"],
                    "error": feed["error"],
                    "item_count": feed["item_count"],
                }
            )
    return [
        {
            "id": int(row["id"]),
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "status": row["status"],
            "task_id": row["task_id"],
            "trigger": row["trigger"],
            "feeds": grouped[int(row["id"])],
        }
        for row in runs
    ]


def record_feed(
    conn: sqlite3.Connection,
    run_id: int,
    feed_id: str,
    status: str,
    error: str,
    count: int,
) -> None:
    conn.execute(
        """
        INSERT INTO poll_run_feeds(run_id, feed_id, status, error, item_count)
        VALUES (?, ?, ?, ?, ?)
        """,
        (run_id, feed_id, status, error, count),
    )
    conn.commit()


def list_board_records(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT items.*, feeds.name AS source_name, analyses.status, analyses.country_code,
               analyses.title_zh, analyses.summary_zh, analyses.score, analyses.reason,
               analyses.storage_positive, analyses.attributes, analyses.error
        FROM items
        JOIN feeds ON feeds.id = items.feed_id
        LEFT JOIN analyses ON analyses.item_id = items.id
        ORDER BY COALESCE(items.published_at, items.first_seen_at) DESC, items.id DESC
        """
    ).fetchall()
    records = []
    for row in rows:
        record = dict(row)
        raw = record.get("attributes") or "{}"
        try:
            record["attributes"] = json.loads(raw) if isinstance(raw, str) else {}
        except json.JSONDecodeError:
            record["attributes"] = {}
        record["tags"] = []
        records.append(record)
    if records:
        marks = ",".join("?" for _ in records)
        ids = [record["id"] for record in records]
        by_id = {record["id"]: record for record in records}
        tag_rows = conn.execute(
            f"""
            SELECT item_tags.item_id, tags.id, tags.name
            FROM item_tags
            JOIN tags ON tags.id = item_tags.tag_id
            WHERE item_tags.item_id IN ({marks})
            ORDER BY tags.id
            """,
            tuple(ids),
        ).fetchall()
        for row in tag_rows:
            by_id[int(row["item_id"])]["tags"].append({"id": row["id"], "name": row["name"]})
    return records
