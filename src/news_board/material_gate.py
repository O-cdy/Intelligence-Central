"""Title-only prefilter. No phrase table and no HTTP."""

from __future__ import annotations

import json

_LABELS = {"PASS", "UNKNOWN"}


def parse_verdicts(text: str, goal_ids: list[str]) -> dict[str, str] | None:
    """Read one JSON object of goal id to PASS or UNKNOWN.

    A missing goal, an extra label, or unreadable JSON rejects the whole reply.
    """
    start = (text or "").find("{")
    end = (text or "").rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    verdicts = payload.get("verdicts", payload)
    if not isinstance(verdicts, dict):
        return None
    found: dict[str, str] = {}
    for goal_id in goal_ids:
        label = verdicts.get(goal_id)
        if not isinstance(label, str) or label.strip() not in _LABELS:
            return None
        found[goal_id] = label.strip()
    return found


def decisions(goal_ids: list[str], verdicts: dict[str, str] | None) -> dict[str, tuple[str, str]]:
    """Map each goal to a reading status and error.

    Failure, timeout, and bad JSON all become thin. PASS is held. UNKNOWN is thin.
    """
    if verdicts is None:
        return {goal_id: ("thin", "material") for goal_id in goal_ids}
    mapped: dict[str, tuple[str, str]] = {}
    for goal_id in goal_ids:
        label = verdicts.get(goal_id)
        if label == "PASS":
            mapped[goal_id] = ("held", "title")
        elif label == "UNKNOWN":
            mapped[goal_id] = ("thin", "material")
        else:
            return {item: ("thin", "material") for item in goal_ids}
    return mapped
