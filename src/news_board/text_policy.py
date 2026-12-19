"""Who gets shared text, and at which grade. No database access."""


def plan_text(
    *,
    cohort: int,
    text_state: str,
    has_title: bool,
    body: str,
    lede: str,
    goals: list[dict],
) -> str | None:
    """Return title, lede, body, or None. One grade, from text already stored."""
    if int(cohort or 0) != 1:
        return None
    if (text_state or "") == "stopped":
        return None
    if has_title:
        return None
    needs_brief = any(
        goal.get("enabled", True) and goal.get("place_ok") and goal.get("wants_brief")
        for goal in goals or []
    )
    if not needs_brief:
        return "title"
    if (body or "").strip():
        return "body"
    if (lede or "").strip():
        return "lede"
    return "title"
