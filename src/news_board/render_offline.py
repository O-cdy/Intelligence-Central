"""Rebuild var/board.html from the existing local database. No network, no model."""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import render, store
from .config import load_config

EXIT_OK = 0
EXIT_ERROR = 1


def _connect_readonly(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"database is missing: {path}")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def render_existing(config_path: Path | None = None) -> Path:
    root = Path(__file__).resolve().parents[2]
    config = load_config(config_path or (root / "config.yaml"))
    template_path = root / "templates" / "board.html"
    if not template_path.is_file():
        raise FileNotFoundError("board template is missing")
    conn = _connect_readonly(config.database)
    try:
        records = store.list_board_records(conn)
        goals = store.list_goals(conn)
        snapshot = render.build_snapshot(
            records,
            generated_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            timezone=config.timezone,
            title=config.title,
            flag_label=config.flag_label if config.flag_enabled else "",
            recent_days=config.recent_days,
            export_days=config.export_days,
            page_size=config.page_size,
            attribute_filters=list(config.attribute_filters),
            failed_feeds=[],
            topic_catalog=store.active_topics(conn),
            goals=[
                {
                    "id": goal["id"],
                    "name": goal["name"],
                    "name_en": goal.get("name_en") or "",
                    "read_with_model": bool(goal.get("read_with_model")),
                    "topic_ids": store.topic_ids_for_goal(conn, goal),
                }
                for goal in goals
                if goal["enabled"]
            ],
            goal_id="",
        )
    finally:
        conn.close()
    data_path = config.board.with_name("board-data.json")
    render.write_board(snapshot, template_path.read_text(encoding="utf-8"), config.board, data_path)
    return config.board


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        print("usage: python -m news_board render", file=sys.stderr)
        return EXIT_ERROR
    try:
        path = render_existing()
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_ERROR
    print(path)
    return EXIT_OK
