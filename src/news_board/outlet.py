"""One outbound address. Reads scores already stored. Does not fetch or translate."""

from __future__ import annotations

import json

OUTLET_LIMIT = 5


def deliver(config, conn, *, client, now: str) -> int:
    if not config.outlet_enabled or not str(config.outlet_url or "").strip():
        return 0
    sent = 0
    goals = conn.execute("SELECT id, name FROM goals WHERE enabled = 1 ORDER BY id").fetchall()
    for goal in goals:
        rows = conn.execute(
            """
            SELECT items.id, items.title, items.source_url,
                   analyses.title_zh, analyses.summary_zh,
                   goal_readings.score, goal_readings.reason
            FROM goal_readings
            JOIN items ON items.id = goal_readings.item_id
            LEFT JOIN analyses ON analyses.item_id = items.id
            LEFT JOIN outlet_sends
              ON outlet_sends.goal_id = goal_readings.goal_id
             AND outlet_sends.item_id = goal_readings.item_id
            WHERE goal_readings.goal_id = ?
              AND goal_readings.status = 'ok'
              AND goal_readings.score >= ?
              AND outlet_sends.item_id IS NULL
            ORDER BY goal_readings.score DESC, items.id
            LIMIT ?
            """,
            (goal["id"], config.outlet_min_score, OUTLET_LIMIT),
        ).fetchall()
        if not rows:
            continue
        payload = {
            "goal_id": goal["id"],
            "goal_name": goal["name"],
            "items": [
                {
                    "title": row["title"] or "",
                    "title_zh": row["title_zh"] or "",
                    "summary_zh": row["summary_zh"] or "",
                    "score": row["score"],
                    "reason": row["reason"] or "",
                    "source_url": row["source_url"] or "",
                }
                for row in rows
            ],
        }
        status, _body = client(
            "POST",
            config.outlet_url,
            timeout=config.timeout_seconds,
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload, ensure_ascii=False).encode(),
        )
        if status != 200:
            continue
        for row in rows:
            conn.execute(
                """
                INSERT OR IGNORE INTO outlet_sends(goal_id, item_id, sent_at)
                VALUES (?, ?, ?)
                """,
                (goal["id"], row["id"], now),
            )
            sent += 1
        conn.commit()
    return sent
