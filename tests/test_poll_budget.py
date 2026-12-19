import json
from dataclasses import replace
from pathlib import Path

from news_board import http
from news_board.config import ConfigError, load_config
from news_board.poll import _Budget, _Call, _classify_feed_error, _remember_hash, execute
from news_board.store import connect, list_recent_runs
from test_poll import (
    ARTICLE,
    FEED_A,
    FEED_B,
    MODEL,
    FakeNet,
    article,
    board_config,
    envelope,
    posted,
    use_model,
)

ROOT = Path(__file__).parents[1]


def test_budget_zero_is_unlimited_and_positive_cap_stops():
    open_cap = _Budget(cap=0)
    assert open_cap.can_send()
    assert open_cap.remaining() is None
    assert open_cap.consume(5) == 5
    assert open_cap.used == 5
    assert open_cap.stopped == 0

    limited = _Budget(cap=2)
    assert limited.consume(1) == 1
    assert limited.consume(4) == 1
    assert limited.used == 2
    assert limited.stopped == 3
    assert not limited.can_send()
    limited.skip(2)
    assert limited.stopped == 5


def test_classify_feed_error_buckets():
    assert _classify_feed_error(None, 200) == "ok"
    assert _classify_feed_error(None, 500) == "http"
    assert _classify_feed_error(TimeoutError("timed out"), 0) == "timeout"
    assert _classify_feed_error(http.HttpFailure("read timed out"), 0) == "timeout"
    assert _classify_feed_error(http.HttpFailure("response exceeds 10 bytes"), 0) == "http"
    assert _classify_feed_error(http.HttpFailure("unsupported URL scheme: file://x"), 0) == "http"
    assert _classify_feed_error(http.HttpFailure("name or service not known"), 0) == "other"


def test_remember_hash_skips_the_same_spec_retry():
    call = _Call(prompt="p", title="t", content="c", targets=[], parse=None)
    spec = {"prompt_hash": "aa", "model_spec_hash": "bb"}
    _remember_hash(call, spec)
    _remember_hash(call, spec)
    _remember_hash(call, {"prompt_hash": "cc", "model_spec_hash": "dd"})
    assert call.hash_fields() == {"prompt_hash": "aa,cc", "model_spec_hash": "bb,dd"}


def test_max_model_calls_defaults_to_zero_and_rejects_a_negative(tmp_path: Path):
    text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    without = tmp_path / "without.yaml"
    without.write_text(text.replace("  max_model_calls_per_run: 0\n", ""), encoding="utf-8")
    assert load_config(without).max_model_calls_per_run == 0
    override = tmp_path / "override.yaml"
    override.write_text(
        text.replace("max_model_calls_per_run: 0", "max_model_calls_per_run: 7"),
        encoding="utf-8",
    )
    assert load_config(override).max_model_calls_per_run == 7
    broken = tmp_path / "broken.yaml"
    broken.write_text(
        text.replace("max_model_calls_per_run: 0", "max_model_calls_per_run: -1"),
        encoding="utf-8",
    )
    try:
        load_config(broken)
    except ConfigError as exc:
        assert "max_model_calls_per_run" in str(exc)
    else:
        raise AssertionError("negative cap must be rejected")


def test_budget_cap_stops_later_model_calls_and_keeps_unscored_items(tmp_path: Path):
    config = board_config(tmp_path)
    feeds = (
        replace(config.feeds[0], id="a", name="源A", url=FEED_A, enabled=True),
        replace(config.feeds[1], id="b", name="源B", url=FEED_B, enabled=False),
    )
    config = replace(config, feeds=feeds, max_model_calls_per_run=1)
    item_b = "https://example.com/second"
    net = FakeNet(
        {
            FEED_A: (
                200,
                (
                    b'<?xml version="1.0"?><rss><channel>'
                    + b"<item><title>Storm hits Texas</title><link>"
                    + ARTICLE.encode()
                    + b"</link><pubDate>Mon, 09 Nov 2026 01:00:00 GMT</pubDate>"
                    + b"<description>Heavy rain and outages spread across the Texas grid tonight.</description></item>"
                    + b"<item><title>Second storm</title><link>"
                    + item_b.encode()
                    + b"</link><pubDate>Mon, 09 Nov 2026 02:00:00 GMT</pubDate>"
                    + b"<description>More rain</description></item>"
                    + b"</channel></rss>"
                ),
            ),
            ARTICLE: (200, article()),
            item_b: (200, article()),
        },
        envelope(MODEL),
    )
    use_model(config)
    code = execute(
        config,
        client=net,
        environ={"NEWSBOARD_NEWAPI_API_KEY": "test"},
        now="2026-11-09T03:00:00Z",
    )
    assert code == 0
    texts = [posted(item) for item in net.posts]
    assert len(texts) == 2
    assert sum("字段有 schema" in text for text in texts) == 1
    assert any("材料预筛" in text for text in texts)
    conn = connect(config.database)
    recent = list_recent_runs(conn)
    conn.close()
    assert recent[0]["budget_stopped"] > 0
    snapshot = json.loads((tmp_path / "board-data.json").read_text(encoding="utf-8"))
    assert len(snapshot["items"]) == 2
    scores = [item["readings"].get("default", {}).get("score") for item in snapshot["items"]]
    assert scores.count(None) + scores.count(4) == 2
    assert any(score is None for score in scores)
    board = (tmp_path / "board.html").read_text(encoding="utf-8")
    assert "还没打分" in board
