"""Reserved event projection. Disabled calls return nothing and write nothing."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EventProjection:
    item_id: int
    goal_id: str
    score: int | None
    published_at: str
    relevance: str
    item_kind: str
    evidence_ok: str


def project(
    *,
    item_id: int,
    goal_id: str,
    score: int | None,
    score_struct: dict | None,
    published_at: str,
    enabled: bool = False,
) -> list[EventProjection]:
    """Return one projection when a future caller turns the step on.

    The poll loop does not import this module. ``enabled`` stays false until
    a later change registers the step and moves it before render.
    """
    if not enabled:
        return []
    struct = score_struct if isinstance(score_struct, dict) else {}
    return [
        EventProjection(
            item_id=int(item_id),
            goal_id=str(goal_id),
            score=score,
            published_at=published_at or "",
            relevance=str(struct.get("relevance") or "unknown"),
            item_kind=str(struct.get("item_kind") or "other"),
            evidence_ok=str(struct.get("evidence_ok") or "unknown"),
        )
    ]
