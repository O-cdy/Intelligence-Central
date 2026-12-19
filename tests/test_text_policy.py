from pathlib import Path

from news_board.text_policy import plan_text


def test_plan_text_still_picks_one_grade():
    goals = [{"enabled": True, "place_ok": True, "wants_brief": True}]
    assert plan_text(
        cohort=1, text_state="", has_title=False, body="正文", lede="", goals=goals
    ) == "body"
    assert plan_text(
        cohort=1, text_state="", has_title=False, body="", lede="导语足够长", goals=goals
    ) == "lede"
    quiet = [{"enabled": True, "place_ok": True, "wants_brief": False}]
    assert plan_text(
        cohort=1, text_state="", has_title=False, body="正文", lede="", goals=quiet
    ) == "title"


def test_phrase_tables_are_gone():
    source = Path(__file__).parents[1].joinpath("src/news_board/text_policy.py").read_text(encoding="utf-8")
    for name in ("title_on_task", "_AI_TITLE", "_STORAGE_TITLE", "_task_kind"):
        assert name not in source
