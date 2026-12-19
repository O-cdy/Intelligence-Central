"""Standing market pages are not news items.

A chart, a company profile, an options chain, and a press-release index
each have their own link and their own clock time. They are sections of
one ticker, not two reports of one event.
"""

from __future__ import annotations

import re

_SECTION_PAGES = (
    "interactive stock chart",
    "company profile & facts",
    "company profile and facts",
    "options chain",
    "latest press releases & corporate news",
    "latest press releases and corporate news",
)

_TICKER = re.compile(r"\([A-Z0-9][A-Z0-9.\-]{0,14}\)")


def is_section_page(title: str) -> bool:
    text = " ".join((title or "").split())
    folded = text.casefold()
    head = folded.split(" - ", 1)[0].strip()
    if head in _SECTION_PAGES:
        return True
    if not any(mark in folded for mark in _SECTION_PAGES):
        return False
    return _TICKER.search(text) is not None
