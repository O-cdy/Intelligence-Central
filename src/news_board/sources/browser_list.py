"""Browser-rendered lists stay off until page text is already reliable.

The poll does not fetch these feeds. Parsing a saved page also returns nothing,
so a browser list cannot be used to skip the body step.
"""

from __future__ import annotations


class PushSource:
    kind = "push"
    label = "外部推送"

    def parse(self, body: bytes, url: str, feed=None) -> list[dict]:
        return []

    def describe(self, status: int, body: bytes, url: str) -> dict:
        return {
            "connected": False,
            "accepted": False,
            "message": "外部推送用 push 命令入库。正文够长就直接保存，轮询不打开原文页。",
            "titles": [],
            "candidates": [],
            "suggested_name": "",
        }


class BrowserListSource:
    kind = "browser_list"
    label = "浏览器列表（未启用）"

    def parse(self, body: bytes, url: str, feed=None) -> list[dict]:
        return []

    def describe(self, status: int, body: bytes, url: str) -> dict:
        return {
            "connected": False,
            "accepted": False,
            "message": "浏览器列表还没启用。先让打开原文页的源稳定写入正文。",
            "titles": [],
            "candidates": [],
            "suggested_name": "",
        }
