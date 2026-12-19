import json

import pytest

from news_board.analyze import (
    AnalyzeError,
    build_messages,
    content_from_response,
    parse_stage_text,
    parse_translation_text,
    translation_instruction,
)

TRANSLATION = {
    "title_zh": "风暴造成停电",
    "title_en": "Storm causes outages",
    "summary_zh": "多地停电。",
    "summary_en": "Outages spread.",
    "score": 4,
    "country_code": "FR",
}

SCORE = {
    "score": 4,
    "reason": "大面积停电",
    "topics": ["outage"],
    "country_code": "FR",
    "schema": 1,
    "relevance": "related",
    "item_kind": "news",
    "evidence_ok": "yes",
    "basis": "",
}


def test_translation_keeps_the_four_fields_and_ignores_a_score():
    parsed = parse_translation_text("说明\n" + json.dumps(TRANSLATION) + "\n结束")
    assert parsed == {
        "title_zh": "风暴造成停电",
        "title_en": "Storm causes outages",
        "summary_zh": "多地停电。",
        "summary_en": "Outages spread.",
    }


def test_title_only_translation_allows_empty_summaries():
    payload = {
        "title_zh": "风暴造成停电",
        "title_en": "Storm causes outages",
        "summary_zh": "",
        "summary_en": "",
    }
    parsed = parse_translation_text(json.dumps(payload), require_summary=False)
    assert parsed["summary_zh"] == ""
    assert parsed["summary_en"] == ""


def test_lede_instruction_translates_the_paragraph():
    text = translation_instruction("译标题", "写要点", "lede")
    assert "导语" in text
    assert "不要扩写" in text
    assert "要点速览" not in text
    body = translation_instruction("译标题", "写要点", "body")
    assert "要点速览" in body


def test_translation_rejects_an_empty_title():
    payload = dict(TRANSLATION)
    payload["title_zh"] = ""
    with pytest.raises(AnalyzeError, match="title_zh"):
        parse_translation_text(json.dumps(payload))


def test_score_accepts_an_empty_topic_list_and_ignores_country():
    parsed = parse_stage_text(json.dumps({**SCORE, "topics": []}), "score")
    assert parsed["topics"] == []
    assert "country_code" not in parsed
    assert parsed["score"] == 4


def test_score_accepts_eighty_and_rejects_zero():
    parsed = parse_stage_text(json.dumps({**SCORE, "score": 80}), "score")
    assert parsed["score"] == 80
    with pytest.raises(AnalyzeError, match="score"):
        parse_stage_text(json.dumps({**SCORE, "score": 0}), "score")


def test_score_rejects_a_response_that_still_says_tags():
    payload = {"score": 80, "reason": "大面积停电", "tags": ["outage"]}
    with pytest.raises(AnalyzeError, match="topics"):
        parse_stage_text(json.dumps(payload), "score")


@pytest.mark.parametrize("score", [0, 101, True, "4"])
def test_score_rejects_a_bad_number(score):
    with pytest.raises(AnalyzeError, match="score"):
        parse_stage_text(json.dumps({**SCORE, "score": score}), "score")


def test_score_keeps_a_known_basis_and_rejects_an_unknown_one():
    parsed = parse_stage_text(json.dumps({**SCORE, "basis": "threat"}), "score")
    assert parsed["basis"] == "threat"
    assert parsed["score_struct"]["relevance"] == "related"
    assert parsed["score_struct"]["schema"] == 1
    with pytest.raises(AnalyzeError, match="basis"):
        parse_stage_text(json.dumps({**SCORE, "basis": "maybe"}), "score")
    missing = dict(SCORE)
    missing.pop("basis")
    with pytest.raises(AnalyzeError, match="basis"):
        parse_stage_text(json.dumps(missing), "score")


def test_score_rejects_an_unknown_topic():
    with pytest.raises(AnalyzeError, match="unknown topic"):
        parse_stage_text(json.dumps({**SCORE, "topics": ["storage"]}), "score")


def test_messages_fill_the_prompt_and_do_not_send_http():
    messages = build_messages("标题：{title}\n正文：{content}", "Storm", "A" * 20, 10)
    assert messages[0]["content"].endswith("A" * 10)
    assert "Storm" in messages[1]["content"]


def test_response_content_is_read_from_the_chat_envelope():
    content = json.dumps(TRANSLATION, ensure_ascii=False)
    body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    parsed = parse_translation_text(content_from_response(body))
    assert parsed["title_zh"] == "风暴造成停电"

