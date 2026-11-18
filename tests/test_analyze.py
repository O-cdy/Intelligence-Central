import json

import pytest

from news_board.analyze import (
    AnalyzeError,
    build_messages,
    content_from_response,
    parse_stage_text,
    parse_translation_text,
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
    "tags": ["outage"],
    "country_code": "FR",
}


def test_translation_keeps_the_four_fields_and_ignores_a_score():
    parsed = parse_translation_text("说明\n" + json.dumps(TRANSLATION) + "\n结束")
    assert parsed == {
        "title_zh": "风暴造成停电",
        "title_en": "Storm causes outages",
        "summary_zh": "多地停电。",
        "summary_en": "Outages spread.",
    }


def test_translation_rejects_an_empty_title():
    payload = dict(TRANSLATION)
    payload["title_zh"] = ""
    with pytest.raises(AnalyzeError, match="title_zh"):
        parse_translation_text(json.dumps(payload))


def test_score_accepts_an_empty_tag_list_and_ignores_country():
    parsed = parse_stage_text(json.dumps({**SCORE, "tags": []}), "score")
    assert parsed["tags"] == []
    assert "country_code" not in parsed
    assert parsed["score"] == 4


@pytest.mark.parametrize("score", [6, True, "4"])
def test_score_rejects_a_bad_number(score):
    with pytest.raises(AnalyzeError, match="score"):
        parse_stage_text(json.dumps({**SCORE, "score": score}), "score")


def test_score_rejects_an_unknown_tag():
    with pytest.raises(AnalyzeError, match="unknown tag"):
        parse_stage_text(json.dumps({**SCORE, "tags": ["storage"]}), "score")


def test_messages_fill_the_prompt_and_do_not_send_http():
    messages = build_messages("标题：{title}\n正文：{content}", "Storm", "A" * 20, 10)
    assert messages[0]["content"].endswith("A" * 10)
    assert "Storm" in messages[1]["content"]


def test_response_content_is_read_from_the_chat_envelope():
    content = json.dumps(TRANSLATION, ensure_ascii=False)
    body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    parsed = parse_translation_text(content_from_response(body))
    assert parsed["title_zh"] == "风暴造成停电"
