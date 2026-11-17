"""Match a title against topic terms. The body is never consulted."""

from __future__ import annotations

import json
import re
from pathlib import Path

_PUBLISHER = re.compile(r"\s+[-–—]\s+[^-–—]+$")


def _terms_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "topic-terms.json"


def load_seed() -> dict:
    payload = json.loads(_terms_path().read_text(encoding="utf-8"))
    raw = payload.get("exclusions") or []
    exclusions = [str(item).strip() for item in raw if str(item).strip()]
    topics = payload.get("topics") or {}
    cleaned: dict[str, list[str]] = {}
    for key, values in topics.items():
        words = []
        for item in values or []:
            word = str(item).strip()
            if word and word not in words:
                words.append(word)
        cleaned[str(key)] = words
    return {"exclusions": exclusions, "topics": cleaned}


def _pattern(term: str) -> re.Pattern[str]:
    body = re.escape(term)
    if re.search(r"[A-Za-z]", term):
        return re.compile(rf"(?<![A-Za-z]){body}(?![A-Za-z])", re.IGNORECASE)
    return re.compile(body)


def match_title(title: str | None, catalog: list[dict]) -> list[str]:
    """Return topic ids whose terms hit. An exclusion clears the whole title."""
    text = _PUBLISHER.sub("", title or "").strip()
    if not text:
        return []
    seed = load_seed()
    if any(_pattern(term).search(text) for term in seed["exclusions"]):
        return []
    matched: list[str] = []
    for topic in catalog:
        topic_id = str(topic.get("id") or "")
        terms = [str(item).strip() for item in topic.get("terms") or [] if str(item).strip()]
        terms.sort(key=len, reverse=True)
        if topic_id and any(_pattern(term).search(text) for term in terms):
            matched.append(topic_id)
    return matched
