from dataclasses import replace
from pathlib import Path

from news_board.config import load_config
from news_board.outlet import deliver
from news_board.store import connect, init_db, save_goal_reading, sync_feeds, upsert_item

ROOT = Path(__file__).parents[1]


def test_outlet_posts_scored_items_and_does_not_fetch(tmp_path: Path):
    loaded = load_config(ROOT / "config.yaml")
    config = replace(
        loaded,
        database=tmp_path / "board.sqlite",
        outlet_enabled=True,
        outlet_url="https://hook.example/push",
        outlet_min_score=4,
        feeds=loaded.feeds[:1],
    )
    conn = connect(config.database)
    init_db(conn)
    feed = config.feeds[0]
    sync_feeds(conn, [{"id": feed.id, "name": feed.name, "url": feed.url, "enabled": True}])
    high = upsert_item(
        conn,
        {
            "title": "High",
            "summary": "",
            "source_url": "https://example.com/high",
            "canonical_url": "https://example.com/high",
            "published_at": "2026-11-25T00:00:00Z",
            "source_updated_at": None,
            "feed_id": config.feeds[0].id,
        },
        "2026-11-25T00:00:00Z",
    )
    low = upsert_item(
        conn,
        {
            "title": "Low",
            "summary": "",
            "source_url": "https://example.com/low",
            "canonical_url": "https://example.com/low",
            "published_at": "2026-11-25T00:00:00Z",
            "source_updated_at": None,
            "feed_id": config.feeds[0].id,
        },
        "2026-11-25T00:00:00Z",
    )
    save_goal_reading(
        conn,
        "default",
        high,
        {"status": "ok", "score": 5, "reason": "值得看", "tags": []},
        "2026-11-25T01:00:00Z",
    )
    save_goal_reading(
        conn,
        "default",
        low,
        {"status": "ok", "score": 2, "reason": "一般", "tags": []},
        "2026-11-25T01:00:00Z",
    )
    calls = []

    def client(method, url, *, timeout, headers, data=None, landed=None):
        calls.append((method, url))
        return 200, b""

    assert deliver(config, conn, client=client, now="2026-11-25T02:00:00Z") == 1
    assert calls == [("POST", "https://hook.example/push")]
    assert deliver(config, conn, client=client, now="2026-11-25T03:00:00Z") == 0
    assert len(calls) == 1
    conn.close()
