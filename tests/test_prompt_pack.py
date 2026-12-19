from pathlib import Path

import pytest

from news_board.analyze import prompt_hash, build_messages, stage_instruction
from news_board.poll import _score_appendix
from news_board.prompt_pack import PromptPackError, load

ROOT = Path(__file__).parents[1] / "prompts"


def test_loader_expands_rules_and_rejects_a_missing_partial(tmp_path: Path):
    text = load(
        "score/selection.md",
        {"appendix": "任务附录", "topic_line": "topics 可以一个都不选，也可以多选：", "topics": "- outage：停电。"},
        root=ROOT,
    )
    assert "任务附录" in text
    assert "待分析的材料" in text
    assert "正在探索" in text
    (tmp_path / "broken.md").write_text("{{> missing.md}}", encoding="utf-8")
    with pytest.raises(PromptPackError, match="missing"):
        load("broken.md", {}, root=tmp_path)


def test_loader_rejects_a_missing_variable(tmp_path: Path):
    (tmp_path / "need.md").write_text("你好 {{name}}", encoding="utf-8")
    with pytest.raises(PromptPackError, match="name"):
        load("need.md", {}, root=tmp_path)


def test_events_prompts_are_not_loaded():
    with pytest.raises(PromptPackError, match="events"):
        load("events/group-pair.md", {}, root=ROOT)


def test_a_rules_change_changes_the_prompt_hash(tmp_path: Path):
    (tmp_path / "rules").mkdir()
    (tmp_path / "note.md").write_text("{{> rules/safety.md}}", encoding="utf-8")
    (tmp_path / "rules" / "safety.md").write_text("第一版", encoding="utf-8")
    first = prompt_hash(build_messages(load("note.md", {}, root=tmp_path), "题", "文", 20))
    (tmp_path / "rules" / "safety.md").write_text("第二版", encoding="utf-8")
    second = prompt_hash(build_messages(load("note.md", {}, root=tmp_path), "题", "文", 20))
    assert first != second


def test_disabled_merge_returns_nothing():
    from news_board.merge import project

    assert project(
        item_id=1,
        goal_id="ai",
        score=80,
        score_struct={"relevance": "related", "item_kind": "news", "evidence_ok": "yes"},
        published_at="2026-12-16T00:00:00Z",
        enabled=False,
    ) == []
    source = Path(__file__).parents[1].joinpath("src/news_board/poll.py").read_text(encoding="utf-8")
    assert "news_board.merge" not in source
    assert "import merge" not in source


def test_file_header_comments_are_not_sent(tmp_path: Path):
    selection = load(
        "score/selection.md",
        {"appendix": "任务附录", "topic_line": "topics：", "topics": "- outage：停电。"},
        root=ROOT,
    )
    prefilter = load("score/prefilter.md", {"goals": "- ai：AI"}, root=ROOT)
    assert "3e1abc0" not in selection
    assert "3e1abc0" not in prefilter
    assert "不要打 0" in selection
    prompts = tmp_path / "prompts"
    (prompts / "score").mkdir(parents=True)
    (prompts / "translate.md").write_text("译", encoding="utf-8")
    (prompts / "score" / "appendix-demo.md").write_text(
        "<!-- source: keep this out -->\n\n只评这一篇。\n",
        encoding="utf-8",
    )

    class Config:
        prompt_path = prompts / "translate.md"

    text = _score_appendix(Config(), {"id": "demo", "score_prompt": ""})
    assert "<!--" not in text
    assert "只评这一篇" in text
    kept = _score_appendix(Config(), {"id": "demo", "score_prompt": "<!-- 库内保留 -->\n正文"})
    assert "库内保留" in kept


def test_custom_score_prompt_is_an_appendix():
    text = stage_instruction("另一套评分", "score", [{"id": "outage", "name": "停电", "definition": "断电"}])
    assert "另一套评分" in text
    assert "字段有 schema、score、reason、topics" in text
    assert "relevance" in text
