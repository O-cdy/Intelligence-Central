"""Extract visible article text from HTML bytes. No network and no model calls."""

from __future__ import annotations

from html.parser import HTMLParser


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.stack: list[tuple[str, bool]] = []
        self.chunks: list[tuple[tuple[str, ...], bool, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        name = tag.lower()
        if name in {"script", "style", "noscript"}:
            self.skip += 1
            return
        values = {key.lower(): (value or "") for key, value in attrs}
        article_body = "articlebody" in values.get("itemprop", "").replace(" ", "").lower()
        self.stack.append((name, article_body))

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in {"script", "style", "noscript"} and self.skip:
            self.skip -= 1
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == name:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if self.skip or not text:
            return
        tags = tuple(name for name, _flag in self.stack)
        article_body = any(flag for _name, flag in self.stack)
        self.chunks.append((tags, article_body, text))


def _join(chunks, predicate) -> str:
    return "\n".join(text for tags, article_body, text in chunks if predicate(tags, article_body))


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
        lambda tags, _article_body: "body" in tags,
    ):
        text = _join(chunks, predicate).strip()
        if text:
            return text
    return _join(chunks, lambda _tags, _article_body: True).strip()
