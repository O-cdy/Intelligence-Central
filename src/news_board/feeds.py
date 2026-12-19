"""Parse RSS and Atom bytes into item records. No network and no database."""

from __future__ import annotations

import base64
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from .extract import is_challenge, is_foreign_list, looks_like_menu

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


GOOGLE_BATCH_URL = "https://news.google.com/_/DotsSplashUi/data/batchexecute"
_HTTPS_IN_BYTES = re.compile(br"https://[^\s\x00-\x1f\"'<>\\]+")
_STAMP_SG = re.compile(r'data-n-a-sg="([^"]+)"')
_STAMP_TS = re.compile(r'data-n-a-ts="([^"]+)"')


def _hostname(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


_SHORT_HOSTS = frozenset(
    {"t.co", "bit.ly", "tinyurl.com", "goo.gl", "ow.ly", "buff.ly", "lnkd.in"}
)


def _google_host(url: str) -> bool:
    host = _hostname(url)
    return host == "google.com" or host.endswith(".google.com") or host.startswith("news.google.")


def short_link(url: str) -> bool:
    """True for a shortener host. The path is not parsed."""
    return _hostname(url) in _SHORT_HOSTS


def publisher_landing(url: str) -> str:
    """Article URL after a short link resolves. Empty when it is still not one."""
    raw = (url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return ""
    if short_link(raw) or _google_host(raw):
        return ""
    return raw


def _offsite_https(url: str) -> str:
    raw = (url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() != "https" or not parts.hostname:
        return ""
    if _google_host(raw):
        return ""
    return raw


def _url_in_token(token: str) -> str:
    pad = "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(token + pad)
    except (ValueError, TypeError):
        return ""
    for match in _HTTPS_IN_BYTES.finditer(raw):
        found = _offsite_https(match.group(0).decode("ascii", "ignore"))
        if found:
            return found
    return ""


def article_url(source_url: str) -> str:
    """Publisher article for a subscription link. No network.

    A normal article link is returned unchanged. A Google News article token
    is decoded locally. An empty string means the caller must not treat this
    link as the article.
    """
    raw = (source_url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"}:
        return ""
    path = parts.path or ""
    if _google_host(raw) and path.rstrip("/").endswith("/url"):
        query = dict(parse_qsl(parts.query, keep_blank_values=False))
        return _offsite_https(query.get("url") or query.get("q") or "")
    if _google_host(raw) and "/articles/" in path:
        return _url_in_token(path.rstrip("/").rsplit("/", 1)[-1])
    if _google_host(raw):
        return ""
    return raw


def google_article(source_url: str) -> bool:
    parts = urlsplit(source_url or "")
    return _google_host(source_url or "") and "/articles/" in (parts.path or "")


def google_stamp(html: str) -> tuple[str, str]:
    """Timestamp and signature from a Google News article shell. No network."""
    text = html or ""
    stamp = _STAMP_TS.search(text)
    signature = _STAMP_SG.search(text)
    if stamp is None or signature is None or not stamp.group(1).isdigit():
        return "", ""
    return stamp.group(1), signature.group(1)


def google_batch_body(article_id: str, timestamp: str, signature: str) -> bytes:
    inner = json.dumps(
        [
            "garturlreq",
            [
                [
                    "X",
                    "X",
                    ["X", "X"],
                    None,
                    None,
                    1,
                    1,
                    "US:en",
                    None,
                    1,
                    None,
                    None,
                    None,
                    None,
                    None,
                    0,
                    1,
                ],
                "X",
                "X",
                1,
                [1, 1, 1],
                1,
                1,
                None,
                0,
                0,
                None,
                0,
            ],
            article_id,
            int(timestamp),
            signature,
        ],
        separators=(",", ":"),
    )
    payload = json.dumps([[["Fbv4je", inner, None, "generic"]]], separators=(",", ":"))
    return urlencode({"f.req": payload}).encode("ascii")


def batch_article(payload: bytes) -> tuple[str, str]:
    """Read a batchexecute body. Mark is ready, empty, or broken."""
    text = payload.decode("utf-8", "replace").lstrip()
    if text.startswith(")]}'"):
        text = text.split("\n", 1)[-1]
    text = text.lstrip()
    head, sep, tail = text.partition("\n")
    if sep and head.strip().isdigit():
        text = tail
    try:
        envelopes = json.loads(text)
    except json.JSONDecodeError:
        return "", "broken"
    if not isinstance(envelopes, list):
        return "", "broken"
    saw = False
    for env in envelopes:
        if not (isinstance(env, list) and len(env) >= 3 and env[0] == "wrb.fr" and env[1] == "Fbv4je"):
            continue
        saw = True
        if not isinstance(env[2], str):
            return "", "empty"
        try:
            inner = json.loads(env[2])
        except json.JSONDecodeError:
            return "", "broken"
        if isinstance(inner, list) and inner and inner[0] == "garturlres" and len(inner) > 1:
            found = _offsite_https(str(inner[1] or ""))
            return (found, "ready") if found else ("", "empty")
        return "", "empty"
    return ("", "empty") if saw else ("", "broken")


def subscription_record(
    *,
    title: str,
    summary: str,
    content: str,
    source_url: str,
    published_at: str | None,
    source_updated_at: str | None,
    author: str = "",
    categories: list | None = None,
    source_guid: str = "",
    language: str = "",
    rss_source_name: str = "",
    rss_source_url: str = "",
    comments_url: str = "",
    assets: list | None = None,
    title_via: str = "",
    summary_via: str = "",
    link_via: str = "",
    published_via: str = "",
    updated_via: str = "",
) -> dict:
    """One item shape for every source. No network and no database.

    Title, summary, and content are stripped here. A generic click-through
    tail is cut from the summary and the body. The article link is kept
    as given. A body that is only a copy of the summary is cleared.
    """
    link = (source_url or "").strip()
    plain_title = _plain(title or "")
    lede = strip_subscription_tail(_plain(summary or ""), plain_title)
    body = strip_subscription_tail(_plain(content or ""), plain_title)
    if body and lede and body == lede:
        body = ""
    names = []
    for name in categories or []:
        cleaned = _plain(str(name))
        if cleaned and cleaned not in names:
            names.append(cleaned)
    cleaned_assets = []
    for asset in assets or []:
        if not isinstance(asset, dict):
            continue
        url = str(asset.get("url") or "").strip()
        role = str(asset.get("role") or "")
        if role not in {"enclosure", "media", "thumbnail", "page", "meta"}:
            continue
        if not url.lower().startswith("http"):
            continue
        cleaned_assets.append(
            {"role": role, "url": url, "mime": str(asset.get("mime") or "")}
        )
    return {
        "title": plain_title or link,
        "summary": lede,
        "content": body,
        "source_url": link,
        "canonical_url": canonicalize(link),
        "published_at": published_at or None,
        "source_updated_at": source_updated_at or None,
        "extra_state": "checked",
        "author": _plain(author or ""),
        "categories": names,
        "source_guid": (source_guid or "").strip(),
        "language": (language or "").strip(),
        "rss_source_name": _plain(rss_source_name or ""),
        "rss_source_url": (rss_source_url or "").strip(),
        "comments_url": (comments_url or "").strip(),
        "assets": cleaned_assets,
        "image_state": "present" if cleaned_assets else "none",
        "title_via": title_via or "",
        "summary_via": summary_via or "",
        "link_via": link_via or "",
        "published_via": published_via or "",
        "updated_via": updated_via or "",
    }


def qualified_feed_body(content: str, summary: str, min_chars: int) -> tuple[str, str]:
    """Return a stored body and the summary to keep.

    Long text that is not a menu is the body. A shorter remainder fills an
    empty summary and is not stored as the body.
    """
    text = (content or "").strip()
    lede = summary or ""
    if text and (is_challenge(text, min_chars) or is_foreign_list(text)):
        return "", lede
    if len(text) >= min_chars and not looks_like_menu(text):
        return text, lede
    if text and not lede.strip():
        lede = text
    return "", lede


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


_MEDIA = "http://search.yahoo.com/mrss/"
_DC = "http://purl.org/dc/elements/1.1/"


def _clark(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        uri, local = tag[1:].split("}", 1)
        return uri, local
    return "", tag


def _has(node: ET.Element, name: str) -> bool:
    return any(_local(child.tag) == name for child in list(node))


def _attr_lang(node: ET.Element) -> str:
    for key, value in node.attrib.items():
        if key.rsplit("}", 1)[-1] == "lang" and (value or "").strip():
            return value.strip()
    return ""


def _feed_language(root: ET.Element) -> str:
    for node in root.iter():
        if _local(node.tag) not in {"channel", "feed"}:
            continue
        text = _text(node, "language")
        if text:
            return text
        lang = _attr_lang(node)
        if lang:
            return lang
    return _attr_lang(root)


def _author(node: ET.Element) -> str:
    for child in list(node):
        if _local(child.tag) != "author":
            continue
        name = _text(child, "name")
        if name:
            return name
    for child in list(node):
        uri, local = _clark(child.tag)
        if local == "creator" and uri in {"", _DC}:
            creator = "".join(child.itertext()).strip()
            if creator:
                return creator
    return _text(node, "author")


def _categories(node: ET.Element) -> list[str]:
    found = []
    for child in list(node):
        if _local(child.tag) != "category":
            continue
        text = "".join(child.itertext()).strip()
        if text and text not in found:
            found.append(text)
    return found


def _rss_source(node: ET.Element) -> tuple[str, str]:
    for child in list(node):
        if _local(child.tag) != "source":
            continue
        return "".join(child.itertext()).strip(), (child.attrib.get("url") or "").strip()
    return "", ""


def _comments(node: ET.Element) -> str:
    text = _text(node, "comments")
    if text.lower().startswith("http"):
        return text
    for child in list(node):
        if _local(child.tag) != "link":
            continue
        rel = (child.attrib.get("rel") or "").lower()
        href = (child.attrib.get("href") or "").strip()
        if rel == "replies" and href.lower().startswith("http"):
            return href
    return ""


def _assets(node: ET.Element) -> list[dict]:
    found = []
    for child in list(node):
        uri, local = _clark(child.tag)
        url = (child.attrib.get("url") or "").strip()
        if not url.lower().startswith("http"):
            continue
        mime = child.attrib.get("type") or ""
        if local == "enclosure":
            found.append({"role": "enclosure", "url": url, "mime": mime})
        elif uri == _MEDIA and local == "content":
            found.append({"role": "media", "url": url, "mime": mime})
        elif uri == _MEDIA and local == "thumbnail":
            found.append({"role": "thumbnail", "url": url, "mime": ""})
    return found


def _text(node: ET.Element, name: str) -> str:
    for child in list(node):
        if _local(child.tag) != name:
            continue
        text = "".join(child.itertext()).strip()
        if text:
            return text
    return ""


def strip_subscription_tail(value: str, title: str = "") -> str:
    """Cut a stored summary or body at a generic click-through tail.

    The cut uses the same markers as the lede. It does not look at the site
    name, and it keeps whatever article text came before the marker.
    A trailing "The post" plus this item's own title is removed after that.
    The same words elsewhere in the text stay.
    """
    raw = (value or "").strip()
    if not raw:
        return ""
    lowered = raw.casefold()
    cut = len(raw)
    for marker in _LEDE_TAILS:
        index = lowered.find(marker.casefold())
        if index >= 0:
            cut = min(cut, index)
    text = raw[:cut].strip()
    words = (title or "").split()
    if not words:
        return text
    title_re = r"\s+".join(re.escape(word) for word in words)
    return re.sub(rf"\s*the\s+post\s+{title_re}\s*$", "", text, count=1, flags=re.IGNORECASE).strip()


def lede_text(title: str, summary: str) -> str:
    """Publisher paragraph worth showing. A click-through tail is not a lede."""
    text = strip_subscription_tail(summary or "", title or "")
    if not text:
        return ""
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
    feed_language = _feed_language(root)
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
        title = _text(node, "title")
        description = _text(node, "description")
        summary_text = _text(node, "summary")
        if description:
            summary = description
            summary_via = "rss:description"
        elif summary_text:
            summary = summary_text
            summary_via = "rss:summary"
        elif _has(node, "description"):
            summary = ""
            summary_via = "rss:description"
        elif _has(node, "summary"):
            summary = ""
            summary_via = "rss:summary"
        else:
            summary = ""
            summary_via = "rss:absent"
        content = _text(node, "encoded") or _text(node, "content")
        if _has(node, "pubDate"):
            published = parse_published(_text(node, "pubDate"))
            published_via = "rss:pubDate"
        elif _has(node, "published"):
            published = parse_published(_text(node, "published"))
            published_via = "rss:published"
        else:
            published = None
            published_via = "rss:absent"
        if _has(node, "updated"):
            source_updated = parse_published(_text(node, "updated"))
            updated_via = "rss:updated"
        elif _has(node, "modified"):
            source_updated = parse_published(_text(node, "modified"))
            updated_via = "rss:modified"
        else:
            source_updated = None
            updated_via = "rss:absent"
        source_name, source_home = _rss_source(node)
        items.append(
            subscription_record(
                title=title,
                summary=summary,
                content=content,
                source_url=source_url,
                published_at=published,
                source_updated_at=source_updated,
                author=_author(node),
                categories=_categories(node),
                source_guid=_text(node, "guid") or _text(node, "id"),
                language=_attr_lang(node) or feed_language,
                rss_source_name=source_name,
                rss_source_url=source_home,
                comments_url=_comments(node),
                assets=_assets(node),
                title_via="rss:title" if _has(node, "title") else "rss:link",
                summary_via=summary_via,
                link_via="rss:link",
                published_via=published_via,
                updated_via=updated_via,
            )
        )
    return items
