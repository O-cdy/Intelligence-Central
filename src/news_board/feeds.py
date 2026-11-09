"""Parse RSS bytes into item records. No network and no database."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

_DROP_QUERY = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
}
_TAG = re.compile(r"<[^>]+>")


def canonicalize(url: str, base: str = "") -> str:
    absolute = urljoin(base, url.strip())
    parts = urlsplit(absolute)
    host = (parts.hostname or "").lower()
    default_port = (parts.scheme == "http" and parts.port == 80) or (
        parts.scheme == "https" and parts.port == 443
    )
    if parts.port and not default_port:
        host = f"{host}:{parts.port}"
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    query = urlencode([(key, value) for key, value in pairs if key not in _DROP_QUERY])
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), host, path, query, ""))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(node: ET.Element, name: str) -> str:
    for child in list(node):
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return ""


def _plain(value: str) -> str:
    return " ".join(_TAG.sub(" ", unescape(value)).split())


def parse_published(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rss(data: bytes, feed_url: str) -> list[dict]:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"invalid RSS: {exc}") from exc
    items = []
    for node in root.iter():
        if _local(node.tag) != "item":
            continue
        link = _text(node, "link")
        if not link:
            continue
        source_url = urljoin(feed_url, link)
        title = _plain(_text(node, "title")) or source_url
        summary = _plain(_text(node, "description"))
        published = parse_published(_text(node, "pubDate") or _text(node, "date"))
        items.append(
            {
                "title": title,
                "summary": summary,
                "source_url": source_url,
                "canonical_url": canonicalize(source_url),
                "published_at": published,
            }
        )
    return items
