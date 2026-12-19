"""JSON lists. Dotted field paths select the rows. No network and no model."""

from __future__ import annotations

import json
from urllib.parse import urljoin

from ..feeds import canonicalize, parse_published, subscription_record


def _at(node, path: str):
    current = node
    for part in (path or "").split("."):
        if not part:
            continue
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _paths(feed) -> dict[str, str]:
    def pick(name: str, default: str) -> str:
        value = "" if feed is None else str(getattr(feed, name, "") or "")
        return value or default

    return {
        "items": pick("json_items", "items"),
        "title": pick("json_title", "title"),
        "link": pick("json_link", "url"),
        "summary": pick("json_summary", "summary"),
        "body": pick("json_body", "body"),
        "published": pick("json_published", "published"),
    }


def parse_list(body: bytes, page_url: str, feed=None) -> list[dict]:
    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return []
    paths = _paths(feed)
    rows = _at(payload, paths["items"])
    if isinstance(payload, list) and paths["items"] == "items":
        rows = payload
    if not isinstance(rows, list):
        return []
    items = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(_at(row, paths["title"]) or "").strip()
        link = str(_at(row, paths["link"]) or "").strip()
        if len(title) < 4 or not link:
            continue
        source_url = urljoin(page_url, link)
        canonical = canonicalize(source_url)
        if canonical in seen:
            continue
        seen.add(canonical)
        summary_node = _at(row, paths["summary"])
        body_node = _at(row, paths["body"])
        published_raw = _at(row, paths["published"])
        published = parse_published(str(published_raw)) if published_raw else None
        items.append(
            subscription_record(
                title=title,
                summary="" if summary_node is None else str(summary_node),
                content="" if body_node is None else str(body_node),
                source_url=source_url,
                published_at=published,
                source_updated_at=None,
                title_via=f"json:{paths['title']}",
                summary_via=(
                    "json:absent" if summary_node is None else f"json:{paths['summary']}"
                ),
                link_via=f"json:{paths['link']}",
                published_via=(
                    "json:absent"
                    if published_raw is None
                    else f"json:{paths['published']}"
                ),
                updated_via="json:absent",
            )
        )
    return items


class JsonListSource:
    kind = "json_list"
    label = "JSON 列表"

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
            return {
                "connected": True,
                "accepted": True,
                "message": f"连接成功，读到 {len(items)} 条。下面是最近标题。预览不入库。",
                "titles": titles,
                "candidates": [],
                "suggested_name": "",
            }
        return {
            "connected": True,
            "accepted": False,
            "message": "页面打开了，但没有读到 JSON 列表。",
            "titles": [],
            "candidates": [],
            "suggested_name": "",
        }
