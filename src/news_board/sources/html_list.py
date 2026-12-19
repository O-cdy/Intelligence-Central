"""Article lists on an HTML page. Bytes in, the same item fields RSS returns."""

from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from ..feeds import canonicalize, parse_published, subscription_record

_STORY = {"article", "main", "li"}
_MIN_TITLE = 4


def _selector_hit(tag: str, attr: dict, selector: str) -> bool:
    selector = (selector or "").strip()
    if not selector:
        return tag in _STORY
    name, _, klass = selector.partition(".")
    if klass and klass not in set((attr.get("class") or "").split()):
        return False
    return not name or tag == name


class _ListParser(HTMLParser):
    def __init__(self, item_selector: str = "", summary_selector: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.item_selector = item_selector
        self.summary_selector = summary_selector
        self.stack: list[dict] = []
        self.stories: list[dict] = []
        self.done: list[dict] = []
        self.link: dict | None = None
        self.summary: dict | None = None

    def _in_story(self) -> bool:
        return any(frame["story"] for frame in self.stack)

    def handle_starttag(self, tag, attrs) -> None:
        tag = tag.lower()
        attr = {key.lower(): value or "" for key, value in attrs}
        opened = _selector_hit(tag, attr, self.item_selector)
        summarizing = bool(
            self.summary_selector
            and self.stories
            and _selector_hit(tag, attr, self.summary_selector)
        )
        self.stack.append(
            {
                "tag": tag,
                "story": opened or self._in_story(),
                "opened": opened,
                "summary": summarizing,
            }
        )
        if opened:
            self.stories.append({"time": "", "links": [], "summary": ""})
        if summarizing:
            self.summary = {"parts": []}
        if tag == "time" and self.stories and attr.get("datetime"):
            self.stories[-1]["time"] = attr["datetime"].strip()
        if tag == "a" and self.stories:
            self.link = {"href": attr.get("href", "").strip(), "parts": []}

    def handle_data(self, data) -> None:
        if self.link is not None:
            self.link["parts"].append(data)
        if self.summary is not None:
            self.summary["parts"].append(data)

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
                if frame.get("summary") and self.summary is not None and self.stories:
                    self.stories[-1]["summary"] = _title(self.summary["parts"])
                    self.summary = None
                if frame["opened"] and self.stories:
                    self.done.append(self.stories.pop())
            return

    def finish(self) -> list[dict]:
        while self.stories:
            self.done.append(self.stories.pop())
        return self.done


def _title(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


def parse_list(body: bytes, page_url: str, feed=None) -> list[dict]:
    item_selector = "" if feed is None else str(getattr(feed, "list_item", "") or "")
    summary_selector = "" if feed is None else str(getattr(feed, "list_summary", "") or "")
    parser = _ListParser(item_selector, summary_selector)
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
            summary = story.get("summary") or ""
            items.append(
                subscription_record(
                    title=title,
                    summary=summary,
                    content="",
                    source_url=source_url,
                    published_at=published,
                    source_updated_at=None,
                    title_via="html:link_text",
                    summary_via="html:list_summary" if summary.strip() else "html:absent",
                    link_via="html:link",
                    published_via="html:time" if story["time"] else "html:absent",
                    updated_via="html:absent",
                )
            )
    return items


class HtmlListSource:
    kind = "html_list"
    label = "网页文章列表"

    def parse(self, body: bytes, url: str, feed=None) -> list[dict]:
        return parse_list(body, url, feed)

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
        titles = [item["title"] for item in items[:20]]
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
