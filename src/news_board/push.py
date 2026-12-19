"""Accept items pushed from another library. A long body is stored and not fetched."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import load_config
from .feeds import qualified_feed_body, subscription_record
from .store import connect, init_db, save_body, sync_feeds, upsert_item


def ingest_push(conn, feed_id: str, records: list[dict], now: str, min_chars: int) -> int:
    stored = 0
    for record in records:
        raw = str(record.get("url") or record.get("source_url") or "").strip()
        title = str(record.get("title") or "").strip()
        if not raw.lower().startswith("http") or not title:
            continue
        images = record.get("images") or record.get("assets") or []
        assets = []
        for image in images if isinstance(images, list) else []:
            if isinstance(image, str):
                assets.append({"role": "media", "url": image, "mime": ""})
            elif isinstance(image, dict):
                assets.append(
                    {
                        "role": str(image.get("role") or "media"),
                        "url": str(image.get("url") or ""),
                        "mime": str(image.get("mime") or ""),
                    }
                )
        categories = record.get("categories") or []
        if isinstance(categories, str):
            categories = [categories]
        elif not isinstance(categories, list):
            categories = []
        item = subscription_record(
            title=title,
            summary=str(record.get("summary") or ""),
            content=str(record.get("body") or record.get("content") or ""),
            source_url=raw,
            published_at=record.get("published_at") or None,
            source_updated_at=None,
            author=str(record.get("author") or ""),
            categories=[str(name) for name in categories],
            source_guid=str(record.get("guid") or record.get("source_guid") or ""),
            language=str(record.get("language") or ""),
            comments_url=str(record.get("comments_url") or record.get("comments") or ""),
            assets=assets,
            title_via="push:title",
            summary_via="push:summary" if "summary" in record else "push:absent",
            link_via="push:url",
            published_via="push:published_at" if record.get("published_at") else "push:absent",
            updated_via="push:absent",
        )
        if not item["canonical_url"].lower().startswith("http"):
            continue
        body, summary = qualified_feed_body(item["content"], item["summary"], min_chars)
        item["summary"] = summary
        item["feed_id"] = feed_id
        already = conn.execute(
            "SELECT id FROM items WHERE canonical_url = ?",
            (item["canonical_url"],),
        ).fetchone()
        if already is not None:
            continue
        item_id = upsert_item(conn, item, now)
        if body:
            save_body(conn, item_id, "ok", body, now, "push")
        stored += 1
    return stored


def main() -> int:
    if len(sys.argv) < 4:
        print("用法：python -m news_board push <源 id> <json 文件>", file=sys.stderr)
        return 2
    feed_id = sys.argv[2]
    path = Path(sys.argv[3])
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        print("JSON 须是数组", file=sys.stderr)
        return 2
    config = load_config(Path("config.yaml"))
    conn = connect(config.database)
    init_db(conn)
    sync_feeds(
        conn,
        [
            {
                "id": feed.id,
                "name": feed.name,
                "url": feed.url,
                "enabled": feed.enabled,
                "kind": feed.kind,
                "open_page": feed.open_page,
            }
            for feed in config.feeds
        ],
    )
    if conn.execute("SELECT id FROM feeds WHERE id = ?", (feed_id,)).fetchone() is None:
        print("找不到这个源", file=sys.stderr)
        return 2
    count = ingest_push(conn, feed_id, records, config_now(), config.min_chars)
    print(f"写入 {count} 条")
    return 0


def config_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
