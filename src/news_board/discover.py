"""Find a feed address in HTML or XML bytes. No network and no database."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class _AlternateLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "link":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        rel = values.get("rel", "").lower()
        kind = values.get("type", "").lower()
        href = values.get("href", "").strip()
        if "alternate" not in rel or not href:
            return
        if "rss" not in kind and "atom" not in kind:
            return
        self.found.append((href, values.get("title", "").strip()))


def _feed_title(data: bytes) -> str:
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return ""
    if _local(root.tag) not in {"rss", "feed", "RDF"}:
        return ""
    for node in root.iter():
        if _local(node.tag) == "title" and node.text and node.text.strip():
            return " ".join(node.text.split())
    return ""


def inspect_bytes(data: bytes, page_url: str) -> dict:
    title = _feed_title(data)
    if title or _is_feed(data):
        return {
            "kind": "feed",
            "candidates": [{"url": page_url, "title": title or page_url}],
        }
    parser = _AlternateLinks()
    parser.feed(data.decode("utf-8", errors="replace"))
    candidates = []
    seen: set[str] = set()
    for href, link_title in parser.found:
        absolute = urljoin(page_url, href)
        if absolute in seen:
            continue
        seen.add(absolute)
        candidates.append({"url": absolute, "title": link_title or absolute})
    if candidates:
        return {"kind": "links", "candidates": candidates}
    return {"kind": "none", "candidates": []}


def _is_feed(data: bytes) -> bool:
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return False
    return _local(root.tag) in {"rss", "feed", "RDF"}
