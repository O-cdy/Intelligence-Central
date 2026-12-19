"""Poll step registry. poll.py calls enabled steps in this fixed order."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    name: str
    enabled: bool = True


_STEPS: list[Step] = []
_NAMES: set[str] = set()


def register(name: str, *, enabled: bool = True) -> None:
    """Record a named step. Later registrations with the same name are ignored."""
    key = str(name or "").strip()
    if not key or key in _NAMES:
        return
    _NAMES.add(key)
    _STEPS.append(Step(name=key, enabled=enabled))


def registered_steps() -> tuple[Step, ...]:
    return tuple(_STEPS)


def enabled_step_names() -> tuple[str, ...]:
    return tuple(step.name for step in _STEPS if step.enabled)


# Fixed order. poll.py calls these by name. Steps do not orchestrate each other.
register("ingest")
register("rule_tags")
register("fetch_body")
register("score")
register("translate")
register("open_lede")
register("render")
register("outlet")
# Reserved. This stage does not implement clustering or write group ids.
register("merge", enabled=False)
