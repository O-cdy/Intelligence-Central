"""RSS and Atom. Bytes in, items or a connection report out. No network."""

from __future__ import annotations

from ..discover import inspect_bytes
from ..feeds import parse_rss


class RssSource:
    kind = "rss"
    label = "RSS / Atom"

    def parse(self, body: bytes, url: str, feed=None) -> list[dict]:
        return parse_rss(body, url)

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
        found = inspect_bytes(body, url)
        if found["kind"] == "feed":
            items = parse_rss(body, url)
            titles = [item["title"] for item in items[:5] if item.get("title")]
            count = len(items)
            if titles:
                message = f"连接成功，读到 {count} 条。下面是最近标题。"
            else:
                message = "连接成功。这是订阅源，但没有读到标题，仍可保存。"
            suggested = found["candidates"][0]["title"] if found["candidates"] else ""
            if suggested == url:
                suggested = ""
            return {
                "connected": True,
                "accepted": True,
                "message": message,
                "titles": titles,
                "candidates": [],
                "suggested_name": suggested,
            }
        if found["kind"] == "links":
            return {
                "connected": True,
                "accepted": False,
                "message": "页面打开了，但它本身不是订阅源。可以用下面的地址再测一次。",
                "titles": [],
                "candidates": found["candidates"],
                "suggested_name": "",
            }
        return {
            "connected": True,
            "accepted": False,
            "message": "页面打开了，但不是 RSS 或 Atom。",
            "titles": [],
            "candidates": [],
            "suggested_name": "",
        }
