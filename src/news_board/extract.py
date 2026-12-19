"""Extract visible article text from HTML bytes. No network and no model calls."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

_SKIP = {"script", "style", "noscript"}
_CHROME = {"nav", "footer", "header", "aside", "dialog"}
_ROLES = {"navigation", "banner", "contentinfo"}


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool, bool]] = []
        self.chunks: list[tuple[tuple[str, ...], bool, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        name = tag.lower()
        values = {key.lower(): (value or "") for key, value in attrs}
        roles = {part.strip().lower() for part in values.get("role", "").split()}
        chrome = name in _SKIP or name in _CHROME or bool(roles & _ROLES)
        article_body = "articlebody" in values.get("itemprop", "").replace(" ", "").lower()
        self.stack.append((name, article_body, chrome))

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == name:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text or any(chrome for _name, _flag, chrome in self.stack):
            return
        tags = tuple(name for name, _flag, _chrome in self.stack)
        article_body = any(flag for _name, flag, _chrome in self.stack)
        self.chunks.append((tags, article_body, text))


def _join(chunks, predicate) -> str:
    return "\n".join(text for tags, article_body, text in chunks if predicate(tags, article_body))


def _is_menu(lines: list[str]) -> bool:
    if len(lines) < 6:
        return False
    short = sum(1 for line in lines if len(line) <= 40)
    prose = sum(1 for line in lines if len(line) >= 80)
    return prose < 2 and short / len(lines) >= 0.7


def looks_like_menu(text: str) -> bool:
    """True when the text is a menu, or a menu sits in front of the article."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if _is_menu(lines):
        return True
    for index, line in enumerate(lines):
        if len(line) >= 80:
            return _is_menu(lines[:index])
    return False


_CHALLENGE_MARKS = (
    "not a bot",
    "not a robot",
    "security check",
    "are you human",
    "you are human",
    "verify you are",
    "captcha",
    "enable javascript",
    "javascript is required",
    "javascript and cookies",
    "cookies must be enabled",
    "checking your browser",
    "why am i seeing this",
    "verification is automatic",
    "prove you are",
)
_DATE_LINE = re.compile(
    r"(?i)^(?:"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
    r")$"
)
_READ_LINE = re.compile(r"(?i)^\d+\s+min(?:ute)?s?\s+read$")


def _plain_lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _challenge_piece(text: str) -> bool:
    folded = " ".join(text.casefold().split())
    return any(mark in folded for mark in _CHALLENGE_MARKS)


def _without_challenge(text: str) -> str:
    kept: list[str] = []
    for line in _plain_lines(text):
        parts = re.split(r"(?<=[.!?])\s+", line)
        plain = [part.strip() for part in parts if part.strip() and not _challenge_piece(part)]
        if plain:
            kept.append(" ".join(plain))
    return "\n".join(kept).strip()


def is_challenge(text: str, min_chars: int) -> bool:
    """True when the layer is a bot check once those sentences are removed.

    A title sitting in the check does not keep the layer. A real article that
    mentions a check keeps the remaining prose when it still reaches min_chars.
    """
    raw = (text or "").strip()
    if not raw or not _challenge_piece(raw):
        return False
    return len(_without_challenge(raw)) < min_chars


def _separator(line: str) -> bool:
    return bool(_DATE_LINE.match(line) or _READ_LINE.match(line))


def _sentence_marks(text: str) -> int:
    cleaned = text.replace("...", " ").replace("…", " ")
    return len(re.findall(r"[.!?](?:\s+[A-Z]|\s*$)", cleaned))


def _developed(block: str) -> bool:
    text = " ".join(block.split())
    if not text:
        return False
    if _sentence_marks(text) >= 3:
        return True
    if text.endswith("...") or text.endswith("…"):
        return False
    return len(text) >= 400 and _sentence_marks(text) >= 1


def is_foreign_list(text: str) -> bool:
    """True when the layer is other stories, not one developed article.

    A line that is only a date, or only a reading time, separates stories.
    Three separators with no developed passage between them reject the layer.
    A title that appears as one of those headlines does not keep it.
    """
    lines = _plain_lines(text)
    if sum(1 for line in lines if _separator(line)) < 3:
        return False
    blocks: list[str] = []
    current: list[str] = []
    for line in lines:
        if _separator(line):
            blocks.append(" ".join(current).strip())
            current = []
            continue
        current.append(line)
    blocks.append(" ".join(current).strip())
    content = [block for block in blocks if block]
    if not content:
        return True
    return all(not _developed(block) for block in content)


def _rejected(text: str, min_chars: int) -> bool:
    return looks_like_menu(text) or is_challenge(text, min_chars) or is_foreign_list(text)


def extract_text(data: bytes) -> str:
    parser = _Collector()
    try:
        parser.feed(data.decode("utf-8", errors="replace"))
    except Exception:
        return ""
    chunks = parser.chunks
    for predicate in (
        lambda tags, article_body: article_body,
        lambda tags, _article_body: "article" in tags,
        lambda tags, _article_body: "main" in tags,
    ):
        text = _join(chunks, predicate).strip()
        if not text:
            continue
        if looks_like_menu(text):
            return ""
        return text
    return ""


class _JsonLd(HTMLParser):
    """JSON-LD sits in script, which the article collector skips."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._capture = False
        self._parts: list[str] = []
        self.blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "script":
            return
        values = {key.lower(): (value or "") for key, value in attrs}
        kind = values.get("type", "").split(";", 1)[0].strip().lower()
        self._capture = kind == "application/ld+json"
        self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._capture:
            self.blocks.append("".join(self._parts))
            self._capture = False
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._parts.append(data)


def _jsonld_bodies(node, found: list[str]) -> None:
    if isinstance(node, dict):
        body = node.get("articleBody")
        if isinstance(body, str) and body.strip():
            found.append(" ".join(body.split()))
        for value in node.values():
            _jsonld_bodies(value, found)
    elif isinstance(node, list):
        for item in node:
            _jsonld_bodies(item, found)


def _script_bodies(data: bytes) -> list[str]:
    parser = _JsonLd()
    try:
        parser.feed(data.decode("utf-8", errors="replace"))
    except Exception:
        return []
    found: list[str] = []
    for block in parser.blocks:
        block = block.strip()
        if not block:
            continue
        try:
            _jsonld_bodies(json.loads(block), found)
        except Exception:
            continue
    return found


def _chunks(data: bytes):
    parser = _Collector()
    try:
        parser.feed(data.decode("utf-8", errors="replace"))
    except Exception:
        return []
    return parser.chunks


def _densest(chunks, min_chars: int) -> tuple[str, bool]:
    """Local stand-in for a readability pass. No extra package.

    The second value is true when a group was only a menu, a check, or a list.
    """
    groups: dict[tuple, list[str]] = {}
    order: list[tuple] = []
    for tags, _article_body, text in chunks:
        parent = tags[:-1] if len(tags) > 1 else tags
        if parent not in groups:
            groups[parent] = []
            order.append(parent)
        groups[parent].append(text)
    best = ""
    rejected = False
    for parent in order:
        joined = "\n".join(groups[parent]).strip()
        if not joined:
            continue
        if _rejected(joined, min_chars):
            rejected = True
            continue
        if len(joined) > len(best):
            best = joined
    return best, rejected


def page_text(data: bytes, min_chars: int) -> tuple[str, str, str]:
    """Pick one layer. Returns status, layer name, and text.

    status is ok, menu, short, or miss. A menu or a short layer does not stop
    the next layer. The caller stores the layer name only on ok.
    """
    chunks = _chunks(data)
    layers = (
        ("itemprop", lambda tags, article_body: article_body),
        ("article", lambda tags, _article_body: "article" in tags),
        ("main", lambda tags, _article_body: "main" in tags),
    )
    candidates: list[tuple[str, str]] = []
    for name, predicate in layers:
        text = _join(chunks, predicate).strip()
        if text:
            candidates.append((name, text))
    for text in _script_bodies(data):
        candidates.append(("jsonld", text))
    dense, dense_rejected = _densest(chunks, min_chars)
    if dense:
        candidates.append(("readability", dense))
    saw_menu = dense_rejected
    short = ""
    for name, text in candidates:
        if _rejected(text, min_chars):
            saw_menu = True
            continue
        if len(text) >= min_chars:
            return "ok", name, text
        if len(text) > len(short):
            short = text
    if short:
        return "short", "", ""
    if saw_menu:
        return "menu", "", ""
    return "miss", "", ""


_REGION = {"header", "footer", "nav", "aside"}
_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_MARKS = (
    "logo",
    "icon",
    "sprite",
    "avatar",
    "share",
    "social",
    "pixel",
    "badge",
    "flag",
    "spacer",
    "favicon",
    "related",
    "recommend",
    "sidebar",
)
_URL_MARKS = _MARKS + (
    "placeholder",
    "fallback",
    "no-image",
    "noimage",
    "default-image",
    "blank",
)
_COLLECTION = (
    "thumb",
    "teaser",
    "stream",
    "card-list",
    "story-list",
)


def _marked(text: str) -> bool:
    folded = (text or "").lower()
    return any(mark in folded for mark in _MARKS)


def _px(value: str) -> int | None:
    text = (value or "").strip().lower()
    if text.endswith("px"):
        text = text[:-2].strip()
    if text.isdigit():
        return int(text)
    return None


def _collection(text: str) -> bool:
    folded = (text or "").lower()
    return any(mark in folded for mark in _COLLECTION)


def _decorative_url(url: str) -> bool:
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = (parts.path or "").lower()
    if host == "facebook.com" and path.startswith("/tr"):
        return True
    if "/illustrations/" in path:
        return True
    if "/themes/" in path and "/assets/" in path:
        return True
    return any(mark in (host + path) for mark in _URL_MARKS)


class _Images(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str, bool]] = []
        self.found: list[tuple[str, str]] = []
        self.pages: list[tuple[str, bool]] = []
        self.saw_article_body = False
        self.saw_article = False
        self.saw_main = False

    def handle_starttag(self, tag: str, attrs) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}
        name = tag.lower()
        blob = f"{values.get('class', '')} {values.get('id', '')}"
        itemprop = values.get("itemprop", "").replace(" ", "").lower()
        article_body = "articlebody" in itemprop or any(item[2] for item in self.stack)
        if article_body:
            self.saw_article_body = True
        if name == "article":
            self.saw_article = True
        if name == "main":
            self.saw_main = True
        parent = self.stack[-1][1] if self.stack else ""
        ancestors = " ".join(item[1] for item in self.stack)
        region = name in _REGION or any(item[0] in _REGION for item in self.stack)
        in_article = name == "article" or any(item[0] == "article" for item in self.stack)
        in_main = name == "main" or any(item[0] == "main" for item in self.stack)
        if name == "meta" and (values.get("property") or values.get("name") or "").lower() == "og:image":
            content = values.get("content") or ""
            if content:
                self.found.append(("meta", content))
        if name == "img" and values.get("src"):
            width = _px(values.get("width", ""))
            height = _px(values.get("height", ""))
            tiny = width is not None and height is not None and width <= 32 and height <= 32
            kept = not (
                region
                or _marked(blob)
                or _marked(parent)
                or _collection(blob)
                or _collection(ancestors)
                or tiny
            )
            self.pages.append((values["src"], in_article, in_main, kept, article_body))
        if name not in _VOID:
            self.stack.append((name, blob, article_body))

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == name:
                del self.stack[index:]
                return


def page_assets(data: bytes, page_url: str) -> list[dict]:
    """Image addresses from one HTML page. No per-site selectors.

    Placeholder and illustration addresses are left out. A page image also has
    to sit in the article region when the page has one. Enclosure addresses are
    not read here.
    """
    parser = _Images()
    try:
        parser.feed(data.decode("utf-8", errors="replace"))
    except Exception:
        return []
    found = list(parser.found)
    for raw, in_article, in_main, kept, article_body in parser.pages:
        if not kept:
            continue
        if parser.saw_article_body and not article_body:
            continue
        if not parser.saw_article_body and parser.saw_article and not in_article:
            continue
        if not parser.saw_article_body and not parser.saw_article and parser.saw_main and not in_main:
            continue
        found.append(("page", raw))
    result = []
    seen: set[tuple[str, str]] = set()
    for role, raw in found:
        url = urljoin(page_url, raw.strip())
        if not url.lower().startswith("http") or _decorative_url(url):
            continue
        key = (role, url)
        if key in seen:
            continue
        seen.add(key)
        result.append({"role": role, "url": url, "mime": ""})
    return result
