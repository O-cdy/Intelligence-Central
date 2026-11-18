"""SQLite reads and writes. Does not parse RSS, HTML, or model text."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import geo
from .tags import SEED_TAGS, VOCAB_VERSION
from .topics import load_seed, match_title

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
    title_en TEXT,
    summary_zh TEXT,
    summary_en TEXT,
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
CREATE TABLE IF NOT EXISTS indicators (
    id TEXT PRIMARY KEY,
    vocabulary TEXT NOT NULL,
    name TEXT NOT NULL,
    definition TEXT NOT NULL DEFAULT '',
    parent_id TEXT REFERENCES indicators(id),
    status TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '',
    continent TEXT NOT NULL DEFAULT '',
    lat REAL,
    lon REAL,
    terms TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS goals (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    feed_ids TEXT NOT NULL DEFAULT '[]',
    place_ids TEXT NOT NULL DEFAULT '[]',
    topic_ids TEXT NOT NULL DEFAULT '[]',
    translate_model TEXT NOT NULL DEFAULT '',
    translate_prompt TEXT NOT NULL DEFAULT '',
    brief_model TEXT NOT NULL DEFAULT '',
    brief_prompt TEXT NOT NULL DEFAULT '',
    score_model TEXT NOT NULL DEFAULT '',
    score_prompt TEXT NOT NULL DEFAULT '',
    read_with_model INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS goal_readings (
    goal_id TEXT NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL REFERENCES items(id),
    status TEXT NOT NULL,
    title_zh TEXT,
    title_en TEXT,
    summary_zh TEXT,
    summary_en TEXT,
    score INTEGER,
    reason TEXT,
    model TEXT,
    error TEXT,
    analyzed_at TEXT NOT NULL,
    tag_source TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (goal_id, item_id)
);
CREATE TABLE IF NOT EXISTS goal_reading_tags (
    goal_id TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    tag_id TEXT NOT NULL REFERENCES indicators(id),
    PRIMARY KEY (goal_id, item_id, tag_id),
    FOREIGN KEY (goal_id, item_id) REFERENCES goal_readings(goal_id, item_id) ON DELETE CASCADE
);
"""

DEFAULT_GOAL_ID = "default"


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


def _json_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item)]
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item)]


def _dumps(values) -> str:
    return json.dumps([str(item) for item in values if str(item)], ensure_ascii=False)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _read_prompt(name: str) -> str:
    path = _repo_root() / "prompts" / name
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()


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


def _seed_indicators(conn: sqlite3.Connection) -> None:
    path = _repo_root() / "data" / "countries.json"
    if path.is_file():
        for row in json.loads(path.read_text(encoding="utf-8")):
            conn.execute(
                """
                INSERT INTO indicators(
                    id, vocabulary, name, definition, parent_id, status, kind,
                    continent, lat, lon
                ) VALUES (?, 'place', ?, '', NULL, 'active', 'country', ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                (
                    row["code"],
                    row["name"],
                    row.get("continent") or "",
                    row.get("lat"),
                    row.get("lon"),
                ),
            )
    conn.execute(
        """
        INSERT INTO indicators(
            id, vocabulary, name, definition, parent_id, status, kind, continent, lat, lon
        ) VALUES ('EU', 'place', '欧盟', '跨会员国的欧洲联盟事务，不是单个国家。', NULL,
                  'active', 'region', '欧洲', 50.5, 4.5)
        ON CONFLICT(id) DO NOTHING
        """
    )
    for tag in SEED_TAGS:
        conn.execute(
            """
            INSERT INTO indicators(
                id, vocabulary, name, definition, parent_id, status, kind, continent, lat, lon
            ) VALUES (?, 'topic', ?, ?, NULL, ?, '', '', NULL, NULL)
            ON CONFLICT(id) DO NOTHING
            """,
            (tag["id"], tag["name"], tag["definition"], tag["status"]),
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


def _backfill_countries(conn: sqlite3.Connection, now: str) -> None:
    rows = conn.execute("SELECT id, title FROM items").fetchall()
    for row in rows:
        assign_country(conn, int(row["id"]), geo.match_country(row["title"] or ""), now)


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _ensure_v7_columns(conn: sqlite3.Connection) -> None:
    for table in ("analyses", "goal_readings"):
        names = _column_names(conn, table)
        if "title_en" not in names:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN title_en TEXT")
        if "summary_en" not in names:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN summary_en TEXT")


def _ensure_v6_columns(conn: sqlite3.Connection) -> None:
    if "terms" not in _column_names(conn, "indicators"):
        conn.execute("ALTER TABLE indicators ADD COLUMN terms TEXT NOT NULL DEFAULT '[]'")
    if "read_with_model" not in _column_names(conn, "goals"):
        conn.execute(
            "ALTER TABLE goals ADD COLUMN read_with_model INTEGER NOT NULL DEFAULT 0"
        )
    if "tag_source" not in _column_names(conn, "goal_readings"):
        conn.execute(
            "ALTER TABLE goal_readings ADD COLUMN tag_source TEXT NOT NULL DEFAULT ''"
        )


def _parse_terms(value) -> list[str]:
    if isinstance(value, list):
        raw = value
    else:
        text = str(value or "").strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return []
        raw = parsed if isinstance(parsed, list) else []
    terms: list[str] = []
    for item in raw:
        word = str(item).strip()
        if word and word not in terms:
            terms.append(word)
    return terms


def _seed_topic_terms(conn: sqlite3.Connection) -> None:
    seed = load_seed()["topics"]
    rows = conn.execute(
        """
        SELECT id, terms FROM indicators
        WHERE vocabulary = 'topic'
        """
    ).fetchall()
    for row in rows:
        if _parse_terms(row["terms"]):
            continue
        words = seed.get(row["id"]) or []
        if not words:
            continue
        conn.execute(
            "UPDATE indicators SET terms = ? WHERE id = ?",
            (json.dumps(words, ensure_ascii=False), row["id"]),
        )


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


def init_db(conn: sqlite3.Connection) -> None:
    version = _stored_version(conn)
    if version not in (None, 1, 2, 3, 4, 5, 6, 7):
        raise RuntimeError(f"unsupported schema version: {version}")
    conn.executescript(SCHEMA)
    _ensure_run_v2(conn)
    _ensure_v6_columns(conn)
    _ensure_v7_columns(conn)
    _seed_tags(conn)
    _seed_indicators(conn)
    _seed_topic_terms(conn)
    _ensure_default_goal(conn)
    if version is None:
        conn.execute("INSERT INTO schema_meta(version) VALUES (7)")
    elif version < 7:
        if version < 6:
            if version < 5:
                _backfill_countries(conn, "1970-01-01T00:00:00Z")
            conn.execute(
                "UPDATE goal_readings SET tag_source = 'model' WHERE status = 'ok'"
            )
            conn.execute("UPDATE goals SET read_with_model = 0")
            _backfill_rule_readings(conn, "1970-01-01T00:00:00Z")
        conn.execute("UPDATE schema_meta SET version = 7")
    conn.commit()


def active_tags(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, name, definition
        FROM indicators
        WHERE vocabulary = 'topic' AND status = 'active'
        ORDER BY id
        """
    ).fetchall()
    if rows:
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "definition": row["definition"],
                "vocab_version": VOCAB_VERSION,
            }
            for row in rows
        ]
    legacy = conn.execute(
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
        for row in legacy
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


def assign_country(conn: sqlite3.Connection, item_id: int, code: str, now: str) -> None:
    """Store the gazetteer country without touching a translation, score, or tag."""
    chosen = (code or "UN").strip().upper() or "UN"
    conn.execute(
        """
        INSERT INTO analyses(item_id, status, country_code, attributes, analyzed_at)
        VALUES (?, 'pending', ?, '{}', ?)
        ON CONFLICT(item_id) DO UPDATE SET
            country_code = excluded.country_code
        """,
        (item_id, chosen, now),
    )
    conn.commit()


def save_analysis(conn: sqlite3.Connection, item_id: int, result: dict, now: str) -> bool:
    current = analysis_status(conn, item_id)
    if current == "ok":
        return False
    attributes = result.get("attributes") if isinstance(result.get("attributes"), dict) else {}
    payload = (
        result.get("status"),
        result.get("country_code"),
        result.get("title_zh"),
        result.get("title_en"),
        result.get("summary_zh"),
        result.get("summary_en"),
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
            status, country_code, title_zh, title_en, summary_zh, summary_en, score, reason,
            storage_positive, attributes, model, error, analyzed_at, item_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(item_id) DO UPDATE SET
            status = excluded.status,
            country_code = COALESCE(excluded.country_code, analyses.country_code),
            title_zh = excluded.title_zh,
            title_en = excluded.title_en,
            summary_zh = excluded.summary_zh,
            summary_en = excluded.summary_en,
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
        known = {row["id"] for row in conn.execute("SELECT id FROM tags")}
        for tag_id in result["tags"]:
            if not isinstance(tag_id, str) or tag_id not in known:
                continue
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
               analyses.title_zh, analyses.title_en, analyses.summary_zh, analyses.summary_en,
               analyses.score, analyses.reason,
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
        _attach_places(conn, by_id)
        _attach_readings(conn, by_id)
    return records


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


def _attach_places(conn: sqlite3.Connection, by_id: dict) -> None:
    rows = conn.execute(
        """
        SELECT id, name, continent, lat, lon
        FROM indicators
        WHERE vocabulary = 'place' AND status = 'active'
        """
    ).fetchall()
    places = {row["id"]: row for row in rows}
    for record in by_id.values():
        place = places.get(record.get("country_code") or "")
        if place is None:
            continue
        record["place_name"] = place["name"]
        record["place_continent"] = place["continent"]
        record["place_lat"] = place["lat"]
        record["place_lon"] = place["lon"]


def _attach_readings(conn: sqlite3.Connection, by_id: dict) -> None:
    for record in by_id.values():
        record["readings"] = {}
    ids = list(by_id)
    if not ids:
        return
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"""
        SELECT * FROM goal_readings
        WHERE item_id IN ({marks})
        """,
        tuple(ids),
    ).fetchall()
    tag_rows = conn.execute(
        f"""
        SELECT goal_reading_tags.goal_id, goal_reading_tags.item_id, indicators.id, indicators.name
        FROM goal_reading_tags
        JOIN indicators ON indicators.id = goal_reading_tags.tag_id
        WHERE goal_reading_tags.item_id IN ({marks})
        ORDER BY indicators.id
        """,
        tuple(ids),
    ).fetchall()
    tags: dict[tuple, list] = {}
    for row in tag_rows:
        key = (row["goal_id"], int(row["item_id"]))
        tags.setdefault(key, []).append({"id": row["id"], "name": row["name"]})
    for row in rows:
        item_id = int(row["item_id"])
        reading = {
            "status": row["status"],
            "title_zh": row["title_zh"] or "",
            "title_en": row["title_en"] or "",
            "summary_zh": row["summary_zh"] or "",
            "summary_en": row["summary_en"] or "",
            "score": row["score"],
            "reason": row["reason"] or "",
            "tag_source": row["tag_source"] or "",
            "tags": tags.get((row["goal_id"], item_id), []),
        }
        by_id[item_id]["readings"][row["goal_id"]] = reading
        if row["goal_id"] == DEFAULT_GOAL_ID and row["status"] == "ok":
            by_id[item_id]["title_zh"] = reading["title_zh"]
            by_id[item_id]["title_en"] = reading["title_en"]
            by_id[item_id]["summary_zh"] = reading["summary_zh"]
            by_id[item_id]["summary_en"] = reading["summary_en"]
            by_id[item_id]["score"] = reading["score"]
            by_id[item_id]["reason"] = reading["reason"]
            by_id[item_id]["tags"] = list(reading["tags"])
            by_id[item_id]["tag_source"] = reading["tag_source"]
            by_id[item_id]["status"] = "ok"
        elif row["goal_id"] == DEFAULT_GOAL_ID and not by_id[item_id].get("tag_source"):
            by_id[item_id]["tag_source"] = reading["tag_source"]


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
    return [
        {
            "id": row["id"],
            "vocabulary": row["vocabulary"],
            "name": row["name"],
            "definition": row["definition"],
            "parent_id": row["parent_id"] or "",
            "status": row["status"],
            "kind": row["kind"],
            "continent": row["continent"],
            "lat": row["lat"],
            "lon": row["lon"],
            "terms": _parse_terms(row["terms"]) if row["vocabulary"] == "topic" else [],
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


def _clean_id(value: str) -> str:
    text = str(value or "").strip()
    if not text or any(char.isspace() for char in text) or len(text) > 64:
        raise ValueError("编号无效")
    return text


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
        "SELECT 1 FROM goal_reading_tags WHERE tag_id = ? LIMIT 1",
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


def delete_goal(conn: sqlite3.Connection, goal_id: str) -> None:
    if get_goal(conn, goal_id) is None:
        raise ValueError("找不到这个目标任务")
    if goal_id == DEFAULT_GOAL_ID:
        raise ValueError("默认任务不能删除")
    conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    conn.commit()
