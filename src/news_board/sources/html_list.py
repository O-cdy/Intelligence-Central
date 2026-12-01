"""Article lists on an HTML page. Bytes in, the same item fields RSS returns."""

from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from ..feeds import canonicalize, parse_published

_STORY = {"article", "main", "li"}
_MIN_TITLE = 4


class _ListParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.stories: list[dict] = []
        self.done: list[dict] = []
        self.link: dict | None = None

    def _in_story(self) -> bool:
        return any(frame["story"] for frame in self.stack)

    def handle_starttag(self, tag, attrs) -> None:
        tag = tag.lower()
        attr = {key.lower(): value or "" for key, value in attrs}
        opened = tag in _STORY
        self.stack.append({"tag": tag, "story": opened or self._in_story(), "opened": opened})
        if opened:
            self.stories.append({"time": "", "links": []})
        if tag == "time" and self.stories and attr.get("datetime"):
            self.stories[-1]["time"] = attr["datetime"].strip()
        if tag == "a" and self.stories:
            self.link = {"href": attr.get("href", "").strip(), "parts": []}

    def handle_data(self, data) -> None:
        if self.link is not None:
            self.link["parts"].append(data)

    def handle_endtag(self, tag) -> None:
        tag = tag.lower()
        if tag == "a" and self.link is not None and self.stories:
            self.stories[-1]["links"].append(self.link)
            self.link = None
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] != tag:
                continue
            closing = self.stack[index:]
            del self.stack[index:]
            for frame in reversed(closing):
                if frame["opened"] and self.stories:
                    self.done.append(self.stories.pop())
            return

    def finish(self) -> list[dict]:
        while self.stories:
            self.done.append(self.stories.pop())
        return self.done


def _title(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


def parse_list(body: bytes, page_url: str) -> list[dict]:
    parser = _ListParser()
    parser.feed(body.decode("utf-8", errors="replace"))
    parser.close()
    seen: set[str] = set()
    items = []
    page = canonicalize(page_url)
    for story in parser.finish():
        published = parse_published(story["time"]) if story["time"] else None
        for link in story["links"]:
            href = link["href"].strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            source_url = urljoin(page_url, href)
            split = urlsplit(source_url)
            if split.scheme.lower() not in {"http", "https"}:
                continue
            if not split.path or split.path == "/":
                continue
            canonical = canonicalize(source_url)
            title = _title(link["parts"])
            if len(title) < _MIN_TITLE or canonical in seen or canonical == page:
                continue
            seen.add(canonical)
            items.append(
                {
                    "title": title,
                    "summary": "",
                    "source_url": source_url,
                    "canonical_url": canonical,
                    "published_at": published,
                    "source_updated_at": None,
                }
            )
    return items


class HtmlListSource:
    kind = "html_list"
    label = "网页文章列表"

    def parse(self, body: bytes, url: str) -> list[dict]:
        return parse_list(body, url)

    def describe(self, status: int, body: bytes, url: str) -> dict:
        if status != 200:
            return {
                "connected": False,
                "accepted": False,
                "message": f"连接失败：HTTP {status}",
                "titles": [],
                "candidates": [],
                "suggested_name": "",
            }
        items = parse_list(body, url)
        titles = [item["title"] for item in items[:5]]
        if titles:
            message = f"连接成功，读到 {len(items)} 条。下面是最近标题。"
            return {
                "connected": True,
                "accepted": True,
                "message": message,
                "titles": titles,
                "candidates": [],
                "suggested_name": "",
            }
        return {
            "connected": True,
            "accepted": False,
            "message": "页面打开了，但没有读到文章链接。",
            "titles": [],
            "candidates": [],
            "suggested_name": "",
        }
