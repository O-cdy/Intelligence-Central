"""Parse RSS and Atom bytes into item records. No network and no database."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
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
    parsed = None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        parsed = None
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _link_value(node: ET.Element) -> str:
    for child in list(node):
        if _local(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        rel = (child.attrib.get("rel") or "alternate").lower()
        text = (child.text or "").strip()
        if href and rel == "alternate":
            return href
        if text:
            return text
    return ""


def propose_feed_id(url: str, existing: set[str]) -> str:
    host = (urlsplit(url).hostname or "feed").lower().removeprefix("www.")
    base = re.sub(r"[^a-z0-9]+", "_", host).strip("_") or "feed"
    base = base[:40]
    if base not in existing:
        return base
    number = 2
    while f"{base}_{number}" in existing:
        number += 1
    return f"{base}_{number}"


def parse_rss(data: bytes, feed_url: str) -> list[dict]:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"invalid RSS: {exc}") from exc
    items = []
    for node in root.iter():
        if _local(node.tag) not in {"item", "entry"}:
            continue
        link = _link_value(node)
        if not link:
            continue
        source_url = urljoin(feed_url, link)
        if urlsplit(source_url).scheme.lower() not in {"http", "https"}:
            continue
        title = _plain(_text(node, "title")) or source_url
        summary = _plain(
            _text(node, "description") or _text(node, "summary") or _text(node, "content")
        )
        published = parse_published(_text(node, "pubDate") or _text(node, "published"))
        source_updated = parse_published(_text(node, "updated") or _text(node, "modified"))
        items.append(
            {
                "title": title,
                "summary": summary,
                "source_url": source_url,
                "canonical_url": canonicalize(source_url),
                "published_at": published,
                "source_updated_at": source_updated,
            }
        )
    return items
