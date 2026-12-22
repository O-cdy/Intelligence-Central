"""SQLite reads and writes. Does not parse RSS, HTML, or model text."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import geo
from ..screen import is_section_page
from ..topics import EVENT_TOPICS, load_seed

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    version INTEGER PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS feeds (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    kind TEXT NOT NULL DEFAULT 'rss',
    open_page INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    canonical_url TEXT NOT NULL UNIQUE,
    source_url TEXT NOT NULL,
    feed_id TEXT NOT NULL REFERENCES feeds(id),
    title TEXT NOT NULL,
    summary TEXT,
    published_at TEXT,
    source_updated_at TEXT,
    body_status TEXT NOT NULL,
    body_text TEXT,
    body_via TEXT NOT NULL DEFAULT '',
    first_seen_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    text_cohort INTEGER NOT NULL DEFAULT 0,
    extra_state TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    categories TEXT NOT NULL DEFAULT '',
    source_guid TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    rss_source_name TEXT NOT NULL DEFAULT '',
    rss_source_url TEXT NOT NULL DEFAULT '',
    comments_url TEXT NOT NULL DEFAULT '',
    image_state TEXT NOT NULL DEFAULT '',
    publisher_url TEXT NOT NULL DEFAULT '',
    publisher_state TEXT NOT NULL DEFAULT '',
    title_via TEXT NOT NULL DEFAULT '',
    summary_via TEXT NOT NULL DEFAULT '',
    link_via TEXT NOT NULL DEFAULT '',
    published_via TEXT NOT NULL DEFAULT '',
    updated_via TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS item_assets (
    item_id INTEGER NOT NULL REFERENCES items(id),
    role TEXT NOT NULL,
    url TEXT NOT NULL,
    mime TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (item_id, role, url)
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
    brief_grade TEXT NOT NULL DEFAULT '',
    body_zh TEXT NOT NULL DEFAULT '',
    score INTEGER,
    reason TEXT,
    storage_positive INTEGER,
    attributes TEXT NOT NULL DEFAULT '{}',
    model TEXT,
    error TEXT,
    analyzed_at TEXT NOT NULL,
    prompt_hash TEXT NOT NULL DEFAULT '',
    model_spec_hash TEXT NOT NULL DEFAULT '',
    text_state TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS outlet_sends (
    goal_id TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (goal_id, item_id)
);
CREATE TABLE IF NOT EXISTS poll_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    task_id TEXT NOT NULL DEFAULT '',
    trigger TEXT NOT NULL DEFAULT '',
    undated_count INTEGER NOT NULL DEFAULT 0,
    budget_stopped INTEGER NOT NULL DEFAULT 0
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
    error_class TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (run_id, feed_id)
);
CREATE TABLE IF NOT EXISTS poll_run_accounts (
    run_id INTEGER NOT NULL REFERENCES poll_runs(id),
    bucket TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, bucket)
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
    name_en TEXT NOT NULL DEFAULT '',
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
    read_with_model INTEGER NOT NULL DEFAULT 0,
    qualify_terms TEXT NOT NULL DEFAULT '[]',
    wants_brief INTEGER NOT NULL DEFAULT 0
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
    topic_source TEXT NOT NULL DEFAULT '',
    prompt_hash TEXT NOT NULL DEFAULT '',
    model_spec_hash TEXT NOT NULL DEFAULT '',
    score_basis TEXT NOT NULL DEFAULT '',
    score_struct TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (goal_id, item_id)
);
CREATE TABLE IF NOT EXISTS goal_reading_topics (
    goal_id TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    topic_id TEXT NOT NULL REFERENCES indicators(id),
    PRIMARY KEY (goal_id, item_id, topic_id),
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
    return Path(__file__).resolve().parents[3]

def _read_prompt(name: str) -> str:
    path = _repo_root() / "prompts" / name
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()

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
    for tag in EVENT_TOPICS:
        conn.execute(
            """
            INSERT INTO indicators(
                id, vocabulary, name, definition, parent_id, status, kind, continent, lat, lon
            ) VALUES (?, 'topic', ?, ?, NULL, ?, '', '', NULL, NULL)
            ON CONFLICT(id) DO NOTHING
            """,
            (tag["id"], tag["name"], tag["definition"], tag["status"]),
        )

def _backfill_countries(conn: sqlite3.Connection, now: str) -> None:
    rows = conn.execute("SELECT id, title FROM items").fetchall()
    for row in rows:
        assign_country(conn, int(row["id"]), geo.match_country(row["title"] or ""), now)

def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}

def _ensure_v8_columns(conn: sqlite3.Connection) -> None:
    if "source_updated_at" not in _column_names(conn, "items"):
        conn.execute("ALTER TABLE items ADD COLUMN source_updated_at TEXT")


def _ensure_v11_columns(conn: sqlite3.Connection) -> None:
    if "name_en" not in _column_names(conn, "goals"):
        conn.execute("ALTER TABLE goals ADD COLUMN name_en TEXT NOT NULL DEFAULT ''")


def _ensure_v16_columns(conn: sqlite3.Connection) -> None:
    if "wants_brief" not in _column_names(conn, "goals"):
        conn.execute(
            "ALTER TABLE goals ADD COLUMN wants_brief INTEGER NOT NULL DEFAULT 0"
        )
    if "text_cohort" not in _column_names(conn, "items"):
        conn.execute(
            "ALTER TABLE items ADD COLUMN text_cohort INTEGER NOT NULL DEFAULT 0"
        )
    if "text_state" not in _column_names(conn, "analyses"):
        conn.execute(
            "ALTER TABLE analyses ADD COLUMN text_state TEXT NOT NULL DEFAULT ''"
        )


def _ensure_v12_columns(conn: sqlite3.Connection) -> None:
    if "brief_grade" not in _column_names(conn, "analyses"):
        conn.execute(
            "ALTER TABLE analyses ADD COLUMN brief_grade TEXT NOT NULL DEFAULT ''"
        )

def _ensure_v9_columns(conn: sqlite3.Connection) -> None:
    if "body_zh" not in _column_names(conn, "analyses"):
        conn.execute("ALTER TABLE analyses ADD COLUMN body_zh TEXT NOT NULL DEFAULT ''")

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
    names = _column_names(conn, "goal_readings")
    if "tag_source" not in names and "topic_source" not in names:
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

def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def _rename_topic_schema(conn: sqlite3.Connection) -> None:
    """Move reading links onto topic names before any later statement uses them."""
    if _table_exists(conn, "goal_reading_tags"):
        if _table_exists(conn, "goal_reading_topics"):
            count = conn.execute("SELECT COUNT(*) AS n FROM goal_reading_topics").fetchone()["n"]
            if count:
                raise RuntimeError("goal_reading_topics already has rows")
            conn.execute("DROP TABLE goal_reading_topics")
        conn.execute("ALTER TABLE goal_reading_tags RENAME TO goal_reading_topics")
    if _table_exists(conn, "goal_reading_topics"):
        columns = _column_names(conn, "goal_reading_topics")
        if "tag_id" in columns and "topic_id" not in columns:
            conn.execute(
                "ALTER TABLE goal_reading_topics RENAME COLUMN tag_id TO topic_id"
            )
    if _table_exists(conn, "goal_readings"):
        columns = _column_names(conn, "goal_readings")
        if "tag_source" in columns and "topic_source" not in columns:
            conn.execute(
                "ALTER TABLE goal_readings RENAME COLUMN tag_source TO topic_source"
            )
    if _table_exists(conn, "goals") and "qualify_terms" not in _column_names(conn, "goals"):
        conn.execute(
            "ALTER TABLE goals ADD COLUMN qualify_terms TEXT NOT NULL DEFAULT '[]'"
        )


def _scale_scores(conn: sqlite3.Connection) -> None:
    conn.execute(
        "UPDATE goal_readings SET score = score * 20 WHERE score BETWEEN 1 AND 5"
    )
    conn.execute(
        "UPDATE analyses SET score = score * 20 WHERE score BETWEEN 1 AND 5"
    )


def _scale_goal_prompts(conn: sqlite3.Connection) -> None:
    root = _repo_root() / "data"
    for goal_id, filename in (("ai", "ai-goal.json"), ("disaster", "pilot-goal.json")):
        path = root / filename
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if goal_id == "disaster" and isinstance(payload.get("storage"), dict):
            payload = payload["storage"]
        prompt = str(payload.get("score_prompt") or "").strip()
        if not prompt:
            continue
        conn.execute(
            "UPDATE goals SET score_prompt = ? WHERE id = ?",
            (prompt, goal_id),
        )


def _refresh_topic_copy(conn: sqlite3.Connection) -> None:
    """Write display names from the topic files. A later open does not do this again."""
    from ..topics import load_ai_topics

    def walk(nodes: list) -> None:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            topic_id = str(node.get("id") or "").strip()
            name = str(node.get("name") or "").strip()
            if topic_id and name:
                conn.execute(
                    """
                    UPDATE indicators
                    SET name = ?, definition = ?
                    WHERE id = ? AND vocabulary = 'topic'
                    """,
                    (name, str(node.get("definition") or name).strip(), topic_id),
                )
            children = node.get("children") or []
            if isinstance(children, list):
                walk(children)

    walk(load_ai_topics()["topics"])


def _drop_legacy_tag_tables(conn: sqlite3.Connection) -> None:
    if _table_exists(conn, "item_tags"):
        orphan = conn.execute(
            """
            SELECT tag_id FROM item_tags
            WHERE tag_id NOT IN (SELECT id FROM indicators)
            LIMIT 1
            """
        ).fetchone()
        if orphan is not None:
            raise RuntimeError(
                f"item tag {orphan['tag_id']} is not a topic; migration stopped"
            )
        if _table_exists(conn, "goal_reading_topics"):
            conn.execute(
                """
                INSERT OR IGNORE INTO goal_reading_topics(goal_id, item_id, topic_id)
                SELECT goal_readings.goal_id, item_tags.item_id, item_tags.tag_id
                FROM item_tags
                JOIN goal_readings ON goal_readings.item_id = item_tags.item_id
                JOIN indicators
                  ON indicators.id = item_tags.tag_id
                 AND indicators.vocabulary = 'topic'
                """
            )
        conn.execute("DROP TABLE item_tags")
    if _table_exists(conn, "tags"):
        conn.execute("DROP TABLE tags")



def _ensure_v15_columns(conn: sqlite3.Connection) -> None:
    if "error_class" not in _column_names(conn, "poll_run_feeds"):
        conn.execute(
            "ALTER TABLE poll_run_feeds ADD COLUMN error_class TEXT NOT NULL DEFAULT ''"
        )
    if "undated_count" not in _column_names(conn, "poll_runs"):
        conn.execute(
            "ALTER TABLE poll_runs ADD COLUMN undated_count INTEGER NOT NULL DEFAULT 0"
        )
    if "budget_stopped" not in _column_names(conn, "poll_runs"):
        conn.execute(
            "ALTER TABLE poll_runs ADD COLUMN budget_stopped INTEGER NOT NULL DEFAULT 0"
        )
    if "prompt_hash" not in _column_names(conn, "analyses"):
        conn.execute(
            "ALTER TABLE analyses ADD COLUMN prompt_hash TEXT NOT NULL DEFAULT ''"
        )
    if "model_spec_hash" not in _column_names(conn, "analyses"):
        conn.execute(
            "ALTER TABLE analyses ADD COLUMN model_spec_hash TEXT NOT NULL DEFAULT ''"
        )
    if "prompt_hash" not in _column_names(conn, "goal_readings"):
        conn.execute(
            "ALTER TABLE goal_readings ADD COLUMN prompt_hash TEXT NOT NULL DEFAULT ''"
        )
    if "model_spec_hash" not in _column_names(conn, "goal_readings"):
        conn.execute(
            "ALTER TABLE goal_readings ADD COLUMN model_spec_hash TEXT NOT NULL DEFAULT ''"
        )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS poll_run_accounts (
            run_id INTEGER NOT NULL REFERENCES poll_runs(id),
            bucket TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (run_id, bucket)
        )
        """
    )


_ASSET_ROLES = {"enclosure", "media", "thumbnail", "page", "meta"}


def _ensure_column(conn: sqlite3.Connection, table: str, name: str, ddl: str) -> None:
    if name not in _column_names(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _ensure_v18_columns(conn: sqlite3.Connection) -> None:
    for name in (
        "extra_state",
        "author",
        "categories",
        "source_guid",
        "language",
        "rss_source_name",
        "rss_source_url",
        "comments_url",
        "image_state",
    ):
        _ensure_column(conn, "items", name, "TEXT NOT NULL DEFAULT ''")


def _ensure_v19_columns(conn: sqlite3.Connection) -> None:
    _ensure_column(conn, "items", "publisher_url", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "items", "publisher_state", "TEXT NOT NULL DEFAULT ''")


def _ensure_v20_columns(conn: sqlite3.Connection) -> None:
    for name in ("title_via", "summary_via", "link_via", "published_via", "updated_via"):
        _ensure_column(conn, "items", name, "TEXT NOT NULL DEFAULT ''")


def _ensure_v22_columns(conn: sqlite3.Connection) -> None:
    _ensure_column(
        conn,
        "goal_readings",
        "score_struct",
        "TEXT NOT NULL DEFAULT '{}'",
    )


def _ensure_v21_columns(conn: sqlite3.Connection) -> None:
    _ensure_column(conn, "goal_readings", "score_basis", "TEXT NOT NULL DEFAULT ''")


def _ensure_v17_columns(conn: sqlite3.Connection) -> None:
    if "body_via" not in _column_names(conn, "items"):
        conn.execute("ALTER TABLE items ADD COLUMN body_via TEXT NOT NULL DEFAULT ''")
    if "kind" not in _column_names(conn, "feeds"):
        conn.execute("ALTER TABLE feeds ADD COLUMN kind TEXT NOT NULL DEFAULT 'rss'")
    if "open_page" not in _column_names(conn, "feeds"):
        conn.execute(
            "ALTER TABLE feeds ADD COLUMN open_page INTEGER NOT NULL DEFAULT 0"
        )


def init_db(conn: sqlite3.Connection) -> None:
    """Create or migrate the database.

    国家来自标题规则，写在 analyses.country_code。模型不判断国家。
    规则主题和模型解读都进 goal_readings，topic_source 分别是 rule 和 model。
    analyses 保存这条新闻共用的译文。分数和主题留在目标任务上。
    1 到 5 的旧分数在版本 13 乘以 20。已经大于 5 的不再乘。
    """
    version = _stored_version(conn)
    if version not in (None, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22):
        raise RuntimeError(f"unsupported schema version: {version}")
    conn.executescript(SCHEMA)
    _ensure_run_v2(conn)
    _ensure_v6_columns(conn)
    _ensure_v7_columns(conn)
    _ensure_v8_columns(conn)
    _ensure_v9_columns(conn)
    _ensure_v11_columns(conn)
    _ensure_v12_columns(conn)
    _ensure_v16_columns(conn)
    _ensure_v17_columns(conn)
    _ensure_v18_columns(conn)
    _ensure_v19_columns(conn)
    _ensure_v20_columns(conn)
    _ensure_v21_columns(conn)
    _ensure_v22_columns(conn)
    _rename_topic_schema(conn)
    _seed_indicators(conn)
    _seed_topic_terms(conn)
    from .goals import (
        _backfill_rule_readings,
        _ensure_default_goal,
        apply_ai_topic_tree,
        copy_shared_titles,
        ensure_pv_goal,
        fill_handwritten_goal_names,
        retag_ai_goal,
    )

    _ensure_default_goal(conn)
    copy_shared_titles(conn)
    if version is None:
        apply_ai_topic_tree(conn)
        fill_handwritten_goal_names(conn)
        _ensure_v15_columns(conn)
        conn.execute("UPDATE goals SET wants_brief = read_with_model")
        conn.execute("INSERT INTO schema_meta(version) VALUES (22)")
    elif version < 17:
        if version < 16:
            if version < 14:
                if version < 12:
                    if version < 11:
                        if version < 10:
                            if version < 9:
                                if version < 8:
                                    if version < 7:
                                        if version < 6:
                                            if version < 5:
                                                _backfill_countries(conn, "1970-01-01T00:00:00Z")
                                            conn.execute(
                                                "UPDATE goal_readings SET topic_source = 'model' "
                                                "WHERE status = 'ok'"
                                            )
                                            conn.execute("UPDATE goals SET read_with_model = 0")
                                            _backfill_rule_readings(conn, "1970-01-01T00:00:00Z")
                            apply_ai_topic_tree(conn)
                            retag_ai_goal(conn)
                        fill_handwritten_goal_names(conn)
                if version < 13:
                    _scale_scores(conn)
                    _scale_goal_prompts(conn)
                _refresh_topic_copy(conn)
                conn.execute("UPDATE schema_meta SET version = 14")
            if version < 15:
                _ensure_v15_columns(conn)
            conn.execute("UPDATE goals SET wants_brief = read_with_model")
        conn.execute("UPDATE schema_meta SET version = 17")
    else:
        _ensure_v15_columns(conn)
        _ensure_v17_columns(conn)
    if _stored_version(conn) != 22:
        conn.execute("UPDATE schema_meta SET version = 22")
    ensure_pv_goal(conn)
    _drop_legacy_tag_tables(conn)
    conn.commit()

def sync_feeds(conn: sqlite3.Connection, feeds: list[dict]) -> None:
    ids = []
    for feed in feeds:
        kind = str(feed.get("kind") or "rss")
        open_page = 1 if feed.get("open_page") else 0
        conn.execute(
            """
            INSERT INTO feeds(id, name, url, enabled, kind, open_page)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                url = excluded.url,
                enabled = excluded.enabled,
                kind = excluded.kind,
                open_page = excluded.open_page
            """,
            (
                feed["id"],
                feed["name"],
                feed["url"],
                1 if feed["enabled"] else 0,
                kind,
                open_page,
            ),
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
                published_at = COALESCE(published_at, ?),
                source_updated_at = COALESCE(?, source_updated_at),
                updated_at = ?
            WHERE id = ?
            """,
            (
                item["source_url"],
                item["feed_id"],
                item["title"],
                item.get("summary") or "",
                item.get("published_at") or None,
                item.get("source_updated_at") or None,
                now,
                row["id"],
            ),
        )
        conn.commit()
        return row["id"]
    checked = item.get("extra_state") == "checked"
    if checked:
        categories = item.get("categories") if isinstance(item.get("categories"), list) else []
        extras = (
            "checked",
            item.get("author") or "",
            json.dumps(categories, ensure_ascii=False),
            item.get("source_guid") or "",
            item.get("language") or "",
            item.get("rss_source_name") or "",
            item.get("rss_source_url") or "",
            item.get("comments_url") or "",
            item.get("image_state") or "none",
            item.get("title_via") or "",
            item.get("summary_via") or "",
            item.get("link_via") or "",
            item.get("published_via") or "",
            item.get("updated_via") or "",
        )
    else:
        extras = ("", "", "", "", "", "", "", "", "", "", "", "", "", "")
    cur = conn.execute(
        """
        INSERT INTO items(
            canonical_url, source_url, feed_id, title, summary, published_at,
            source_updated_at, body_status, body_text, first_seen_at, updated_at,
            text_cohort, extra_state, author, categories, source_guid, language,
            rss_source_name, rss_source_url, comments_url, image_state,
            title_via, summary_via, link_via, published_via, updated_via
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'missing', NULL, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item["canonical_url"],
            item["source_url"],
            item["feed_id"],
            item["title"],
            item.get("summary") or "",
            item.get("published_at") or None,
            item.get("source_updated_at") or None,
            now,
            now,
            *extras,
        ),
    )
    item_id = int(cur.lastrowid)
    if checked:
        _insert_assets(conn, item_id, item.get("assets") or [])
    conn.commit()
    return item_id

def save_body(
    conn: sqlite3.Connection,
    item_id: int,
    status: str,
    text: str,
    now: str,
    via: str = "",
) -> None:
    conn.execute(
        """
        UPDATE items
        SET body_status = ?, body_text = ?, body_via = ?, updated_at = ?
        WHERE id = ?
        """,
        (status, text, via, now, item_id),
    )
    conn.commit()

def _insert_assets(conn: sqlite3.Connection, item_id: int, assets) -> None:
    for asset in assets or []:
        if not isinstance(asset, dict):
            continue
        role = str(asset.get("role") or "")
        url = str(asset.get("url") or "").strip()
        if role not in _ASSET_ROLES or not url.lower().startswith("http"):
            continue
        conn.execute(
            """
            INSERT OR IGNORE INTO item_assets(item_id, role, url, mime)
            VALUES (?, ?, ?, ?)
            """,
            (item_id, role, url, str(asset.get("mime") or "")),
        )


def add_page_assets(conn: sqlite3.Connection, item_id: int, assets) -> None:
    """Store page images for a row that was inserted with the shared record.

    Rows that have not been checked keep an empty image_state and no asset rows.
    """
    row = conn.execute(
        "SELECT extra_state FROM items WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None or row["extra_state"] != "checked":
        return
    already = conn.execute(
        """
        SELECT 1 FROM item_assets
        WHERE item_id = ? AND role IN ('page', 'meta')
        LIMIT 1
        """,
        (item_id,),
    ).fetchone()
    if already:
        return
    before = conn.execute(
        "SELECT COUNT(*) FROM item_assets WHERE item_id = ?", (item_id,)
    ).fetchone()[0]
    _insert_assets(conn, item_id, assets)
    after = conn.execute(
        "SELECT COUNT(*) FROM item_assets WHERE item_id = ?", (item_id,)
    ).fetchone()[0]
    if after > before:
        conn.execute(
            """
            UPDATE items SET image_state = 'present'
            WHERE id = ? AND extra_state = 'checked'
            """,
            (item_id,),
        )
    conn.commit()


def save_publisher(conn: sqlite3.Connection, item_id: int, state: str, url: str) -> None:
    """Record one Google exchange. An empty URL is not used as 'not checked'."""
    if state not in {"ready", "empty", "failed", "short"}:
        return
    conn.execute(
        """
        UPDATE items SET publisher_url = ?, publisher_state = ?
        WHERE id = ?
        """,
        (url if state in {"ready", "short"} else "", state, item_id),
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

def save_translation(
    conn: sqlite3.Connection,
    item_id: int,
    result: dict,
    now: str,
    *,
    keep_titles: bool = False,
) -> bool:
    """Write the shared title and text.

    An upgrade from a title or a lede keeps the titles already stored and
    replaces only the brief. body_zh is left untouched.
    """
    row = conn.execute(
        "SELECT status, title_zh, brief_grade, model, prompt_hash, "
        "model_spec_hash FROM analyses WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    current = "" if row is None else (row["brief_grade"] or "")
    incoming = result.get("brief_grade") or ""
    if current == "body":
        return False
    titled = row is not None and row["status"] == "ok" and bool((row["title_zh"] or "").strip())
    if keep_titles:
        if not titled or incoming != "body" or current not in {"", "title", "lede"}:
            return False
    elif titled and not (current == "lede" and incoming == "body"):
        return False
    prompt_hash = result.get("prompt_hash") or ""
    model_spec_hash = result.get("model_spec_hash") or ""
    model = result.get("model")
    if row is not None:
        prev_prompt = row["prompt_hash"] if "prompt_hash" in row.keys() else ""
        prev_spec = row["model_spec_hash"] if "model_spec_hash" in row.keys() else ""
        prev_model = row["model"] or ""
        if prev_prompt and prompt_hash and prev_prompt != prompt_hash:
            prompt_hash = f"{prev_prompt},{prompt_hash}"
        elif prev_prompt and not prompt_hash:
            prompt_hash = prev_prompt
        if prev_spec and model_spec_hash and prev_spec != model_spec_hash:
            model_spec_hash = f"{prev_spec},{model_spec_hash}"
        elif prev_spec and not model_spec_hash:
            model_spec_hash = prev_spec
        if prev_model and model and prev_model != model:
            model = f"{prev_model},{model}"
        elif prev_model and not model:
            model = prev_model
    fields = (
        result.get("title_zh"),
        result.get("title_en"),
        result.get("summary_zh"),
        result.get("summary_en"),
        incoming,
        model,
        prompt_hash,
        model_spec_hash,
        result.get("text_state") or "ok",
        now,
        item_id,
    )
    if keep_titles:
        conn.execute(
            """
            UPDATE analyses SET
                summary_zh = ?, summary_en = ?,
                brief_grade = ?, model = ?, prompt_hash = ?, model_spec_hash = ?,
                text_state = ?, analyzed_at = ?
            WHERE item_id = ?
            """,
            (
                result.get("summary_zh"),
                result.get("summary_en"),
                incoming,
                model,
                prompt_hash,
                model_spec_hash,
                result.get("text_state") or "ok",
                now,
                item_id,
            ),
        )
        conn.commit()
        return True
    if row is None:
        conn.execute(
            """
            INSERT INTO analyses(
                item_id, status, country_code, title_zh, title_en, summary_zh, summary_en,
                brief_grade, attributes, model, prompt_hash, model_spec_hash, text_state,
                analyzed_at
            ) VALUES (?, 'ok', 'UN', ?, ?, ?, ?, ?, '{}', ?, ?, ?, ?, ?)
            """,
            (item_id, *fields[:-1]),
        )
    else:
        conn.execute(
            """
            UPDATE analyses SET
                status = 'ok',
                title_zh = ?, title_en = ?, summary_zh = ?, summary_en = ?,
                brief_grade = ?, model = ?, prompt_hash = ?, model_spec_hash = ?,
                text_state = ?, analyzed_at = ?
            WHERE item_id = ?
            """,
            fields,
        )
    conn.commit()
    return True


def mark_text_state(
    conn: sqlite3.Connection, item_id: int, now: str, state: str, error: str = ""
) -> None:
    """Record shared-text success, failure, or a stop. Failure is not a stop."""
    row = conn.execute(
        "SELECT item_id FROM analyses WHERE item_id = ?", (item_id,)
    ).fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO analyses(
                item_id, status, country_code, attributes, analyzed_at, text_state, error
            ) VALUES (?, 'pending', 'UN', '{}', ?, ?, ?)
            """,
            (item_id, now, state, error),
        )
    else:
        conn.execute(
            """
            UPDATE analyses
            SET text_state = ?, error = ?, analyzed_at = ?
            WHERE item_id = ?
            """,
            (state, error, now, item_id),
        )
    conn.commit()


def mark_text_stopped(
    conn: sqlite3.Connection, item_id: int, now: str, error: str = ""
) -> None:
    """The model answered, and the shared text still cannot be used."""
    mark_text_state(conn, item_id, now, "stopped", error)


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


STALE_RUN_HOURS = 6
INTERRUPTED_STATUS = "interrupted"
INTERRUPTED_REASON = "lock owner gone or started_at older than 6h"


def _parse_utc(value: str | None) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def interrupt_stale_runs(
    conn: sqlite3.Connection,
    now: str,
    *,
    stale_after_hours: int = STALE_RUN_HOURS,
    lock_held: bool = True,
) -> dict:
    """Close leftover running poll rows after the poll lock is held.

    A live poll keeps the lock, so leftover `running` rows are stale when the
    lock was reclaimed, or when started_at is older than the threshold.
    """
    now_dt = _parse_utc(now) or datetime.now(timezone.utc)
    cutoff = now_dt - timedelta(hours=max(1, int(stale_after_hours)))
    closed_runs: list[int] = []
    closed_fires: list[tuple[str, str]] = []
    rows = conn.execute(
        "SELECT id, started_at, task_id FROM poll_runs WHERE status = 'running'"
    ).fetchall()
    for row in rows:
        started = _parse_utc(row["started_at"])
        overdue = started is None or started <= cutoff
        if not (lock_held or overdue):
            continue
        conn.execute(
            "UPDATE poll_runs SET status = ?, finished_at = ? WHERE id = ?",
            (INTERRUPTED_STATUS, now, int(row["id"])),
        )
        closed_runs.append(int(row["id"]))
        task_id = str(row["task_id"] or "")
        if task_id:
            fire_rows = conn.execute(
                """
                SELECT task_id, slot FROM task_fires
                WHERE task_id = ? AND status = 'running'
                """,
                (task_id,),
            ).fetchall()
            for fire in fire_rows:
                conn.execute(
                    """
                    UPDATE task_fires SET status = ?, error = ?
                    WHERE task_id = ? AND slot = ?
                    """,
                    (INTERRUPTED_STATUS, INTERRUPTED_REASON, fire["task_id"], fire["slot"]),
                )
                closed_fires.append((str(fire["task_id"]), str(fire["slot"])))
    orphan_fires = conn.execute(
        "SELECT task_id, slot, started_at FROM task_fires WHERE status = 'running'"
    ).fetchall()
    for fire in orphan_fires:
        started = _parse_utc(fire["started_at"])
        overdue = started is None or started <= cutoff
        if not (lock_held or overdue):
            continue
        conn.execute(
            """
            UPDATE task_fires SET status = ?, error = ?
            WHERE task_id = ? AND slot = ?
            """,
            (INTERRUPTED_STATUS, INTERRUPTED_REASON, fire["task_id"], fire["slot"]),
        )
        closed_fires.append((str(fire["task_id"]), str(fire["slot"])))
    conn.commit()
    return {
        "runs": closed_runs,
        "fires": closed_fires,
        "status": INTERRUPTED_STATUS,
        "reason": INTERRUPTED_REASON,
        "stale_after_hours": stale_after_hours,
    }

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
        SELECT id, started_at, finished_at, status, task_id, trigger,
               undated_count, budget_stopped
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
            SELECT run_id, feed_id, status, error, item_count, error_class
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
                    "error_class": feed["error_class"] or "",
                }
            )
    accounts: dict[int, dict[str, int]] = {int(row["id"]): {} for row in runs}
    if accounts:
        marks = ",".join("?" for _ in accounts)
        account_rows = conn.execute(
            f"""
            SELECT run_id, bucket, count
            FROM poll_run_accounts
            WHERE run_id IN ({marks})
            ORDER BY bucket
            """,
            tuple(accounts),
        ).fetchall()
        for row in account_rows:
            accounts[int(row["run_id"])][str(row["bucket"])] = int(row["count"])
    return [
        {
            "id": int(row["id"]),
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "status": row["status"],
            "task_id": row["task_id"],
            "trigger": row["trigger"],
            "undated_count": int(row["undated_count"] or 0),
            "budget_stopped": int(row["budget_stopped"] or 0),
            "feeds": grouped[int(row["id"])],
            "accounts": accounts[int(row["id"])],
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
    error_class: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO poll_run_feeds(run_id, feed_id, status, error, item_count, error_class)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (run_id, feed_id, status, error, count, error_class or ""),
    )
    conn.commit()


def set_run_counts(
    conn: sqlite3.Connection, run_id: int, *, undated_count: int = 0, budget_stopped: int = 0
) -> None:
    conn.execute(
        """
        UPDATE poll_runs
        SET undated_count = ?, budget_stopped = ?
        WHERE id = ?
        """,
        (int(undated_count), int(budget_stopped), run_id),
    )
    conn.commit()


def add_run_account(conn: sqlite3.Connection, run_id: int, bucket: str, count: int) -> None:
    if count <= 0:
        return
    conn.execute(
        """
        INSERT INTO poll_run_accounts(run_id, bucket, count)
        VALUES (?, ?, ?)
        ON CONFLICT(run_id, bucket) DO UPDATE SET count = poll_run_accounts.count + excluded.count
        """,
        (run_id, bucket, int(count)),
    )
    conn.commit()


def replace_run_accounts(conn: sqlite3.Connection, run_id: int, counts: dict[str, int]) -> None:
    conn.execute("DELETE FROM poll_run_accounts WHERE run_id = ?", (run_id,))
    for bucket, count in counts.items():
        if int(count) <= 0:
            continue
        conn.execute(
            """
            INSERT INTO poll_run_accounts(run_id, bucket, count)
            VALUES (?, ?, ?)
            """,
            (run_id, str(bucket), int(count)),
        )
    conn.commit()

def list_board_records(conn: sqlite3.Connection) -> list[dict]:
    """Rows for the reader.

    国家、标题和要点在 analyses，全任务共用。
    分数、理由和标签只留在 readings 里，不盖到这条记录上。
    """
    rows = conn.execute(
        """
        SELECT items.*, feeds.name AS source_name, analyses.status, analyses.country_code,
               analyses.title_zh, analyses.title_en, analyses.summary_zh, analyses.summary_en,
               analyses.brief_grade, analyses.body_zh,
               analyses.score, analyses.reason,
               analyses.storage_positive, analyses.attributes, analyses.error
        FROM items
        JOIN feeds ON feeds.id = items.feed_id
        LEFT JOIN analyses ON analyses.item_id = items.id
        ORDER BY COALESCE(
            items.published_at, items.source_updated_at, items.first_seen_at
        ) DESC, items.id DESC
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
        if is_section_page(record.get("title") or ""):
            continue
        record["topics"] = []
        records.append(record)
    if records:
        by_id = {record["id"]: record for record in records}
        _attach_places(conn, by_id)
        _attach_readings(conn, by_id)
    return records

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

def _order_tag_rows(rows: list) -> list:
    """Parent before child. Sibling branches stay together."""
    by_id = {row["id"]: row for row in rows}
    children: dict[str, list] = {}
    roots = []
    for row in rows:
        parent = row["parent_id"] or ""
        if parent and parent in by_id:
            children.setdefault(parent, []).append(row)
        else:
            roots.append(row)
    roots.sort(key=lambda row: str(row["id"]))
    for kids in children.values():
        kids.sort(key=lambda row: str(row["id"]))
    ordered: list = []

    def walk(row) -> None:
        ordered.append(row)
        for child in children.get(row["id"], []):
            walk(child)

    for root in roots:
        walk(root)
    return ordered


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
        SELECT goal_reading_topics.goal_id, goal_reading_topics.item_id,
               indicators.id, indicators.name, indicators.parent_id
        FROM goal_reading_topics
        JOIN indicators ON indicators.id = goal_reading_topics.topic_id
        WHERE goal_reading_topics.item_id IN ({marks})
        """,
        tuple(ids),
    ).fetchall()
    grouped: dict[tuple, list] = {}
    for row in tag_rows:
        key = (row["goal_id"], int(row["item_id"]))
        grouped.setdefault(key, []).append(row)
    tags: dict[tuple, list] = {}
    for key, grouped_rows in grouped.items():
        tags[key] = [
            {"id": row["id"], "name": row["name"]} for row in _order_tag_rows(grouped_rows)
        ]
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
            "topic_source": row["topic_source"] or "",
            "error": row["error"] or "",
            "topics": tags.get((row["goal_id"], item_id), []),
        }
        by_id[item_id]["readings"][row["goal_id"]] = reading

def _clean_id(value: str) -> str:
    text = str(value or "").strip()
    if not text or any(char.isspace() for char in text) or len(text) > 64:
        raise ValueError("编号无效")
    return text
