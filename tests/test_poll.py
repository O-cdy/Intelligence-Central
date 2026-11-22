import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from news_board import http, poll
from news_board.config import load_config
from news_board.poll import LockHeld, acquire_lock, execute, main, release_lock
from news_board.store import connect

ROOT = Path(__file__).parents[1]
ARTICLE = "https://example.com/storm"
FEED_A = "https://feeds.example/a"
FEED_B = "https://feeds.example/b"
MODEL = {
    "country_code": "US",
    "title_zh": "风暴造成停电",
    "title_en": "Storm causes outages",
    "summary_zh": "德克萨斯多地停电。",
    "summary_en": "Outages spread across Texas.",
    "score": 4,
    "reason": "停电",
    "tags": ["outage"],
}


def rss(link: str, title: str = "Storm hits Texas") -> bytes:
    return f"""<?xml version="1.0"?>
<rss><channel><item>
<title>{title}</title>
<link>{link}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>
<description>Heavy rain and outages</description>
</item></channel></rss>""".encode()


def article() -> bytes:
    text = "洪水导致大面积停电。" * 40
    return f"<html><body><article>{text}</article></body></html>".encode()


def envelope(payload: dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()


class FakeNet:
    def __init__(self, pages: dict, model: bytes | None = None, fail: set[str] | None = None):
        self.pages = pages
        self.model = model
        self.fail = fail or set()
        self.gets: list[str] = []
        self.posts: list[bytes] = []

    def __call__(self, method, url, *, timeout, headers, data=None):
        if url in self.fail:
            raise http.HttpFailure("HTTP 500")
        if method == "GET":
            self.gets.append(url)
            return self.pages[url]
        self.posts.append(data or b"")
        return 200, self.model or b"{}"


def board_config(tmp_path: Path):
    loaded = load_config(ROOT / "config.yaml")
    return replace(
        loaded,
        database=tmp_path / "board.sqlite",
        board=tmp_path / "board.html",
        logs=tmp_path / "logs",
        lock=tmp_path / "poll.lock",
        prompt_path=ROOT / "prompts" / "translate.md",
        feeds=tuple(feed for feed in loaded.feeds[:2]),
    )


def use_model(config):
    from news_board.store import init_db

    conn = connect(config.database)
    init_db(conn)
    conn.execute("UPDATE goals SET read_with_model = 1")
    conn.commit()
    conn.close()


def test_failed_feed_still_writes_the_board(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(MODEL),
        fail={FEED_B},
    )
    use_model(config)
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"][0]["id"] == "b"
    assert snapshot["items"][0]["tags"] == []
    assert snapshot["items"][0]["score"] is None
    assert snapshot["items"][0]["readings"]["default"]["tags"] == [
        {"id": "outage", "name": "停电"}
    ]
    assert "风暴造成停电" in (tmp_path / "board.html").read_text(encoding="utf-8")
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 1


def test_stale_lock_from_dead_pid_is_reclaimed(tmp_path: Path, monkeypatch):
    lock = tmp_path / "poll.lock"
    lock.write_text("999999", encoding="utf-8")
    monkeypatch.setattr(poll, "_pid_alive", lambda pid: False)
    fd = acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == str(os.getpid())
    release_lock(fd, lock)
    assert not lock.exists()


def test_live_pid_lock_is_still_held(tmp_path: Path):
    lock = tmp_path / "poll.lock"
    lock.write_text(str(os.getpid()), encoding="utf-8")
    with pytest.raises(LockHeld):
        acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == str(os.getpid())


def test_invalid_lock_content_is_still_held(tmp_path: Path):
    lock = tmp_path / "poll.lock"
    lock.write_text("held", encoding="utf-8")
    with pytest.raises(LockHeld):
        acquire_lock(lock)
    assert lock.read_text(encoding="utf-8") == "held"


def test_execute_trims_snapshot_to_export_window(tmp_path: Path):
    config = replace(board_config(tmp_path), export_days=2)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    old_link = "https://example.com/old-storm"
    feed_body = f"""<?xml version="1.0"?>
<rss><channel>
<item><title>New storm</title><link>{ARTICLE}</link>
<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate><description>rain</description></item>
<item><title>Old storm</title><link>{old_link}</link>
<pubDate>Thu, 29 Oct 2026 01:00:00 GMT</pubDate><description>rain</description></item>
</channel></rss>""".encode()
    net = FakeNet(
        {FEED_A: (200, feed_body), ARTICLE: (200, article()), old_link: (200, article())}
    )
    execute(config, client=net, environ={}, now="2026-11-09T02:00:00Z")
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["export_days"] == 2
    assert {item["title"] for item in snapshot["items"]} == {"New storm"}
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 2
    conn.close()


def test_missing_key_keeps_the_rss_title_and_second_run_refreshes_time(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(config, client=net, environ={}, now="2026-11-09T01:00:00Z")
    html = (tmp_path / "board.html").read_text(encoding="utf-8")
    assert "Storm hits Texas" in html
    assert ARTICLE in html
    assert net.posts == []
    execute(config, client=net, environ={}, now="2026-11-09T02:00:00Z")
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["generated_at"] == "2026-11-09T02:00:00Z"
    assert net.posts == []
    conn = connect(config.database)
    count = conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"]
    assert count == 1


def test_model_failure_keeps_the_item_and_the_title_country(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, b"not-json")
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    html = (tmp_path / "board.html").read_text(encoding="utf-8")
    assert "Storm hits Texas" in html
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1
    row = conn.execute("SELECT country_code, score, status FROM analyses").fetchone()
    assert row["country_code"] == "US"
    assert row["score"] is None
    assert row["status"] == "pending"


def test_model_country_does_not_replace_the_title_country(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    wrong = dict(MODEL)
    wrong["country_code"] = "FR"
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(wrong),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute("SELECT country_code, score, title_zh FROM analyses").fetchone()
    assert row["country_code"] == "US"
    assert row["score"] is None
    assert row["title_zh"] == "风暴造成停电"
    scored = conn.execute("SELECT score FROM goal_readings").fetchone()
    assert scored["score"] == 4


def test_successful_analysis_is_not_sent_again(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test"}
    use_model(config)
    execute(config, client=net, environ=env, now="2026-11-09T01:00:00Z")
    assert len(net.posts) == 2
    execute(config, client=net, environ=env, now="2026-11-09T02:00:00Z")
    assert len(net.posts) == 2
    conn = connect(config.database)
    status = conn.execute("SELECT status FROM analyses").fetchone()["status"]
    assert status == "ok"


def test_same_canonical_url_from_two_feeds_is_one_item(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    pages = {
        FEED_A: (200, rss(ARTICLE)),
        FEED_B: (200, rss(ARTICLE + "?utm_source=b")),
        ARTICLE: (200, article()),
    }
    net = FakeNet(pages, envelope(MODEL))
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1
    assert len(net.posts) == 2


def test_subscription_limits_are_sent_with_that_request(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    calls = []

    def client(method, url, *, timeout, headers, data=None):
        calls.append((method, timeout, data))
        return net(method, url, timeout=timeout, headers=headers, data=data)

    use_model(config)
    execute(
        config,
        client=client,
        environ={},
        now="2026-11-09T01:00:00Z",
        targets=[
            {
                "model": "custom-model",
                "base_url": "https://models.example/v1",
                "api_key": "secret",
                "enabled": True,
                "timeout_seconds": 12,
                "max_tokens": 123,
                "temperature": 0.4,
                "retry_limit": 0,
            }
        ],
    )
    posts = [item for item in calls if item[0] == "POST"]
    assert len(posts) == 2
    assert posts[0][1] == 12
    body = json.loads(posts[0][2])
    assert body["model"] == "custom-model"
    assert body["max_tokens"] == 123
    assert body["temperature"] == 0.4
    assert json.loads(posts[1][2])["model"] == "custom-model"


def test_unknown_source_type_fails_only_that_feed(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True, kind="future"),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), FEED_B: (200, rss("https://example.com/other"))},
        envelope(MODEL),
    )
    code = execute(config, client=net, environ={}, now="2026-11-09T03:00:00Z")
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"][0]["id"] == "a"
    assert "还没有这个源类型" in snapshot["failed_feeds"][0]["error"]
    conn = connect(config.database)
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 1


def test_poll_can_limit_itself_to_selected_feeds(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), FEED_B: (200, rss("https://example.com/other"))},
        envelope(MODEL),
    )
    code = execute(
        config,
        client=net,
        environ={},
        now="2026-11-09T03:00:00Z",
        only_feed_ids={"b"},
        task_id="daily",
        trigger="schedule",
    )
    assert code == 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["failed_feeds"] == []
    conn = connect(config.database)
    items = conn.execute("SELECT feed_id FROM items ORDER BY feed_id").fetchall()
    assert [row["feed_id"] for row in items] == ["b"]
    run = conn.execute("SELECT task_id, trigger FROM poll_runs").fetchone()
    assert run["task_id"] == "daily"
    assert run["trigger"] == "schedule"
    logged = conn.execute("SELECT feed_id FROM poll_run_feeds").fetchall()
    assert [row["feed_id"] for row in logged] == ["b"]


def test_pause_leaves_the_remaining_feeds_for_the_next_run(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    seen = {"stop": False}

    def progress(payload):
        if payload.get("step") == "已完成这个源":
            seen["stop"] = True

    net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())},
        envelope(MODEL),
    )
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T04:00:00Z",
        progress=progress,
        should_stop=lambda: seen["stop"],
    )
    assert code == 0
    assert FEED_B not in net.gets
    conn = connect(config.database)
    run = conn.execute("SELECT status FROM poll_runs").fetchone()
    logged = conn.execute(
        "SELECT feed_id, status FROM poll_run_feeds ORDER BY feed_id"
    ).fetchall()
    conn.close()
    assert run["status"] == "paused"
    assert [(row["feed_id"], row["status"]) for row in logged] == [("a", "ok")]


def test_pause_stops_before_the_next_item(tmp_path: Path):
    config = board_config(tmp_path)
    config = replace(
        config,
        feeds=(replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),),
    )
    second = "https://example.com/next"
    body = (
        '<?xml version="1.0"?><rss><channel>'
        f"<item><title>Storm hits Texas</title><link>{ARTICLE}</link>"
        "<pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages</description></item>"
        f"<item><title>River rises</title><link>{second}</link>"
        "<pubDate>Mon, 09 Nov 2026 00:00:00 GMT</pubDate>"
        "<description>Heavy rain and outages</description></item>"
        "</channel></rss>"
    ).encode()
    seen = {"stop": False, "steps": []}

    def progress(payload):
        seen["steps"].append(payload.get("step"))
        if payload.get("step") == "解析" and payload.get("item_index") == 1:
            seen["stop"] = True

    net = FakeNet({FEED_A: (200, body), ARTICLE: (200, article())}, envelope(MODEL))
    use_model(config)
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T05:00:00Z",
        progress=progress,
        should_stop=lambda: seen["stop"],
    )
    assert code == 0
    assert net.gets.count(ARTICLE) == 1
    assert second not in net.gets
    assert len(net.posts) == 2
    assert "拉取订阅" in seen["steps"]
    assert seen["steps"][-1] == "已暂停"
    conn = connect(config.database)
    run = conn.execute("SELECT status FROM poll_runs").fetchone()
    logged = conn.execute("SELECT status, item_count FROM poll_run_feeds").fetchone()
    conn.close()
    assert run["status"] == "paused"
    assert logged["status"] == "paused"
    assert logged["item_count"] == 1


def test_bad_config_and_held_lock_exit_before_work(tmp_path: Path):
    (tmp_path / "config.yaml").write_text("extra: 1\n", encoding="utf-8")
    assert main(["poll"], cwd=tmp_path, environ={}) == 2
    assert not (tmp_path / "board.sqlite").exists()

    text = (ROOT / "config.yaml").read_text(encoding="utf-8").replace("var/", "")
    (tmp_path / "config.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "poll.lock").write_text("held", encoding="utf-8")
    assert main(["poll"], cwd=tmp_path, environ={}) == 2


def _second_goal(config, prompts: dict | None = None):
    from news_board.store import create_goal, get_goal, init_db

    conn = connect(config.database)
    init_db(conn)
    default = get_goal(conn, "default")
    payload = {
        "id": "other",
        "name": "另一任务",
        "enabled": True,
        "feed_ids": [],
        "place_ids": [],
        "topic_ids": [],
        "translate_model": default["translate_model"],
        "translate_prompt": default["translate_prompt"],
        "brief_model": default["brief_model"],
        "brief_prompt": default["brief_prompt"],
        "score_model": default["score_model"],
        "score_prompt": default["score_prompt"],
    }
    if prompts:
        payload.update(prompts)
    create_goal(conn, payload)
    conn.close()


def test_blank_goal_prompts_use_the_supplied_factory_text(tmp_path: Path):
    from news_board.store import get_goal, init_db, update_goal

    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    conn = connect(config.database)
    init_db(conn)
    goal = get_goal(conn, "default")
    goal["translate_prompt"] = ""
    goal["brief_prompt"] = ""
    goal["score_prompt"] = ""
    update_goal(conn, goal)
    conn.close()
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    translate = (ROOT / "prompts" / "translate.md").read_text(encoding="utf-8").strip()
    score = (ROOT / "prompts" / "score.md").read_text(encoding="utf-8").strip()
    systems = [
        json.loads(raw)["messages"][0]["content"] for raw in net.posts
    ]
    sent = "\n".join(systems)
    assert translate in sent
    assert score in sent


def test_chosen_model_order_skips_a_failed_model(tmp_path: Path):
    from news_board.store import get_goal, init_db, update_goal

    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    conn = connect(config.database)
    init_db(conn)
    goal = get_goal(conn, "default")
    chain = ["Qwen/Qwen2.5-7B-Instruct", "gpt-4o-mini"]
    goal["translate_model"] = chain
    goal["brief_model"] = chain
    goal["score_model"] = chain
    update_goal(conn, goal)
    conn.close()
    use_model(config)
    seen = []

    def client(method, url, *, timeout, headers, data=None):
        if method == "GET":
            if url == FEED_A:
                return 200, rss(ARTICLE)
            return 200, article()
        seen.append(json.loads(data)["model"])
        if seen[-1] == "Qwen/Qwen2.5-7B-Instruct":
            return 500, b""
        return 200, envelope(MODEL)

    execute(
        config,
        client=client,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert seen == [
        "Qwen/Qwen2.5-7B-Instruct",
        "deepseek-ai/DeepSeek-V4-Flash",
        "Qwen/Qwen2.5-7B-Instruct",
        "gpt-4o-mini",
    ]
    conn = connect(config.database)
    model = conn.execute("SELECT model FROM goal_readings").fetchone()["model"]
    conn.close()
    assert model == "gpt-4o-mini"


def test_two_goals_fetch_one_feed_and_reuse_the_same_prompt(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    _second_goal(config)
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 1
    assert len(net.posts) == 3
    conn = connect(config.database)
    rows = conn.execute(
        "SELECT goal_id, status, score FROM goal_readings ORDER BY goal_id"
    ).fetchall()
    assert [(row["goal_id"], row["status"], row["score"]) for row in rows] == [
        ("default", "ok", 4),
        ("other", "ok", 4),
    ]
    shared = conn.execute("SELECT title_zh, score FROM analyses").fetchone()
    assert shared["title_zh"] == "风暴造成停电"
    assert shared["score"] is None


def test_different_goal_prompts_call_the_model_again_without_recrawling(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    _second_goal(
        config,
        {
            "translate_prompt": "另一套翻译",
            "brief_prompt": "另一套要点",
            "score_prompt": "另一套评分",
        },
    )
    use_model(config)
    net = FakeNet({FEED_A: (200, rss(ARTICLE)), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert net.gets.count(FEED_A) == 1
    assert net.gets.count(ARTICLE) == 1
    assert len(net.posts) == 3


def test_two_tasks_share_one_translation_and_keep_their_own_scores(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=True),
    )
    config = replace(config, feeds=feeds)
    _second_goal(config, {"score_prompt": "另一套评分"})
    from news_board.store import get_goal, init_db, update_goal

    conn = connect(config.database)
    init_db(conn)
    for goal_id in ("default", "other"):
        goal = get_goal(conn, goal_id)
        goal["feed_ids"] = ["a"]
        update_goal(conn, goal)
    conn.close()
    use_model(config)

    def client(method, url, *, timeout, headers, data=None):
        if method == "GET":
            if url == FEED_B:
                raise AssertionError("unnamed feed was fetched")
            if url == FEED_A:
                return 200, rss(ARTICLE)
            return 200, article()
        system = json.loads(data)["messages"][0]["content"]
        payload = dict(MODEL)
        if "另一套评分" in system:
            payload["score"] = 1
        elif "字段只有 score" in system:
            payload["score"] = 5
        return 200, envelope(payload)

    execute(
        config,
        client=client,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    scores = {
        row["goal_id"]: row["score"]
        for row in conn.execute("SELECT goal_id, score FROM goal_readings")
    }
    shared = conn.execute("SELECT title_zh, score FROM analyses").fetchone()
    conn.close()
    assert scores == {"default": 5, "other": 1}
    assert shared["title_zh"] == "风暴造成停电"
    assert shared["score"] is None


def _feed(*entries: tuple[str, str, str]) -> bytes:
    items = []
    for link, title, published in entries:
        date = f"<pubDate>{published}</pubDate>" if published else ""
        items.append(f"<item><title>{title}</title><link>{link}</link>{date}</item>")
    body = "".join(items)
    return f'<?xml version="1.0"?><rss><channel>{body}</channel></rss>'.encode()


def test_model_off_writes_rule_tags_without_calling_the_model(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    page = _feed(
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 01:00:00 GMT")
    )
    net = FakeNet({FEED_A: (200, page), ARTICLE: (200, article())}, envelope(MODEL))
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    assert net.posts == []
    assert ARTICLE not in net.gets
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert snapshot["goals"][0]["read_with_model"] is False
    item = snapshot["items"][0]
    reading = item["readings"]["default"]
    assert reading["status"] == "rule"
    assert reading["tag_source"] == "rule"
    assert reading["score"] is None
    assert reading["tags"] == [{"id": "outage", "name": "停电"}]
    assert "未读完" not in json.dumps(item, ensure_ascii=False)


def test_model_failure_keeps_the_rule_tag(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,))
    page = _feed(
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 01:00:00 GMT")
    )
    net = FakeNet(
        {FEED_A: (200, page), "https://example.com/out": (200, article())},
        b"not-json",
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    conn = connect(config.database)
    row = conn.execute(
        "SELECT status, tag_source, score FROM goal_readings"
    ).fetchone()
    tags = [item["tag_id"] for item in conn.execute("SELECT tag_id FROM goal_reading_tags")]
    conn.close()
    assert row["status"] == "failed"
    assert row["tag_source"] == "rule"
    assert row["score"] is None
    assert tags == ["outage"]
    assert "Power outage in Texas" in (tmp_path / "board.html").read_text(encoding="utf-8")


def test_each_feed_upgrades_only_three_dated_items_and_tags_go_first(tmp_path: Path):
    config = board_config(tmp_path)
    feed = replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True)
    config = replace(config, feeds=(feed,), model_items_per_feed=2)
    page = _feed(
        ("https://example.com/market", "Markets wobble", "Mon, 09 Nov 2026 03:00:00 GMT"),
        ("https://example.com/out", "Power outage in Texas", "Mon, 09 Nov 2026 02:00:00 GMT"),
        ("https://example.com/war", "Airstrike near the port", "Mon, 09 Nov 2026 01:00:00 GMT"),
        ("https://example.com/old", "Power outage overnight", ""),
    )
    net = FakeNet(
        {
            FEED_A: (200, page),
            "https://example.com/out": (200, article()),
            "https://example.com/war": (200, article()),
        },
        envelope(MODEL),
    )
    use_model(config)
    execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T01:00:00Z",
    )
    sent = b" ".join(net.posts)
    assert len(net.posts) == 4
    assert b"Power outage in Texas" in sent
    assert b"Airstrike near the port" in sent
    assert b"Markets wobble" not in sent
    assert b"Power outage overnight" not in sent
