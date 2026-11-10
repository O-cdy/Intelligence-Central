"""Decide which poll slot an already-local datetime belongs to."""

from __future__ import annotations

from datetime import datetime


def slot_for(schedule: dict, local: datetime) -> str | None:
    """Return the due slot id, or None when this local time is not due yet.

    Callers pass a datetime already in the schedule's local zone. This function
    does not convert timezones, read files, or talk to the network.
    """
    freq = schedule["freq"]
    if freq in {"daily", "weekdays"}:
        if freq == "weekdays" and local.weekday() >= 5:
            return None
        if not _clock_reached(local, schedule["time"]):
            return None
        return f"{local:%Y-%m-%d}"
    if freq == "hourly":
        if local.minute < schedule["minute"]:
            return None
        return f"{local:%Y-%m-%dT%H}"
    raise ValueError(f"unknown freq: {freq}")


def _clock_reached(local: datetime, clock: str) -> bool:
    hour_text, minute_text = clock.split(":", 1)
    return (local.hour, local.minute) >= (int(hour_text), int(minute_text))
