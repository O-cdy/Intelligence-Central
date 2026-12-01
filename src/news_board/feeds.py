"""Parse RSS and Atom bytes into item records. No network and no database."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from .extract import looks_like_menu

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
_PROLOG = re.compile(rb"^(?:\s|<\?[^>]*\?>|<!--.*?-->)*", re.DOTALL)
_LEDE_TAILS = (
    "appeared first on",
    "read the full story",
    "read the full article",
    "continue reading",
    "click here",
    "read more",
    "阅读全文",
    "点击阅读",
)


def _reject_dtd(data: bytes) -> None:
    # 实体声明只能出现在序言里；正文 CDATA 里的 "<!DOCTYPE" 字样不算。
    probe = data[2:].replace(b"\x00", b"") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data
    rest = probe[_PROLOG.match(probe).end() :]
    if rest[:9].upper() == b"<!DOCTYPE":
        raise ValueError("invalid RSS: DTD/entity declarations are not allowed")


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
        if _local(child.tag) != name:
            continue
        text = "".join(child.itertext()).strip()
        if text:
            return text
    return ""


def lede_text(title: str, summary: str) -> str:
    """Publisher paragraph worth showing. A click-through tail is not a lede."""
    raw = (summary or "").strip()
    if not raw:
        return ""
    lowered = raw.casefold()
    cut = len(raw)
    for marker in _LEDE_TAILS:
        index = lowered.find(marker.casefold())
        if index >= 0:
            cut = min(cut, index)
    text = raw[:cut].strip()
    title_clean = (title or "").strip()
    if len(text) < 40 or len(text) <= len(title_clean):
        return ""
    if text.casefold() == title_clean.casefold() or looks_like_menu(text):
        return ""
    return text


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
    _reject_dtd(data)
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
        summary = _plain(_text(node, "description") or _text(node, "summary"))
        content = _plain(_text(node, "encoded") or _text(node, "content"))
        if content and summary and content == summary:
            content = ""
        published = parse_published(_text(node, "pubDate") or _text(node, "published"))
        source_updated = parse_published(_text(node, "updated") or _text(node, "modified"))
        items.append(
            {
                "title": title,
                "summary": summary,
                "content": content,
                "source_url": source_url,
                "canonical_url": canonicalize(source_url),
                "published_at": published,
                "source_updated_at": source_updated,
            }
        )
    return items
