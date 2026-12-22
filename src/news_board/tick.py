"""Run each enabled plan once when its slot is due. This module does not parse feeds."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import load_config
from .jobs import UnknownJob, get_job
from .overlay import (
    apply_overlay,
    endpoint_targets,
    load_overlay,
    read_model_keys,
    task_rows,
)
from .platform_link import remember_route_note, resolve_targets
from .poll import LockHeld, acquire_lock, execute, release_lock
from .schedule import slot_for
from .store import begin_fire, connect, finish_fire, has_fire, init_db


def _tick_targets(root, config, overlay):
    targets, note = resolve_targets(root, endpoint_targets(config, overlay, read_model_keys(root)))
    remember_route_note(root, note)
    if note:
        print(note)
    return targets, note


def tick(
    root,
    now: str,
    *,
    client,
    environ: dict,
    progress=None,
    should_stop=None,
) -> dict:
    """Run due plans at the given UTC timestamp. Never reads the system clock."""
    root = Path(root)
    config = load_config(root / "config.yaml")
    overlay = load_overlay(root)
    config = apply_overlay(config, overlay)
    local = _as_local(now, config.timezone)
    due = []
    for plan in task_rows(config, overlay):
        if not plan["enabled"]:
            continue
        slot = slot_for(plan["schedule"], local)
        if slot is None:
            continue
        due.append((plan, slot))
    if not due:
        return {"ok": True, "skipped": False}

    skipped = False
    conn = connect(config.database)
    try:
        init_db(conn)
        for plan, slot in due:
            if has_fire(conn, plan["id"], slot):
                continue
            try:
                get_job(plan["kind"])
            except UnknownJob as exc:
                _fail_slot(conn, plan["id"], slot, now, str(exc))
                continue
            if plan["kind"] != "poll":
                continue
            try:
                fd = acquire_lock(config.lock)
            except LockHeld:
                skipped = True
                continue
            try:
                begin_fire(conn, plan["id"], slot, now)
                try:
                    targets, note = _tick_targets(root, config, overlay)
                    execute(
                        config,
                        client=client,
                        environ=environ,
                        now=now,
                        targets=targets,
                        only_feed_ids=_only_feed_ids(plan),
                        task_id=plan["id"],
                        trigger="schedule",
                        progress=progress,
                        should_stop=should_stop,
                        route_note=note,
                    )
                except Exception as exc:
                    finish_fire(conn, plan["id"], slot, "failed", str(exc))
                else:
                    finish_fire(conn, plan["id"], slot, _run_status(conn, plan["id"], now), "")
            finally:
                release_lock(fd, config.lock)
    finally:
        conn.close()
    return {"ok": True, "skipped": skipped}


def _as_local(now: str, timezone_name: str) -> datetime:
    parsed = datetime.fromisoformat(now.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(ZoneInfo(timezone_name))


def _only_feed_ids(plan: dict) -> set[str] | None:
    scope = plan["scope"]
    if scope["mode"] == "selected":
        return set(scope["feed_ids"])
    return None


def _fail_slot(conn, task_id: str, slot: str, now: str, error: str) -> None:
    begin_fire(conn, task_id, slot, now)
    finish_fire(conn, task_id, slot, "failed", error)


def _run_status(conn, task_id: str, now: str) -> str:
    row = conn.execute(
        """
        SELECT status FROM poll_runs
        WHERE task_id = ? AND started_at = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (task_id, now),
    ).fetchone()
    if row is None:
        return "failed"
    return str(row["status"])
