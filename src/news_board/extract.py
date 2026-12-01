"""Extract visible article text from HTML bytes. No network and no model calls."""

from __future__ import annotations

from html.parser import HTMLParser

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
