from news_board.material_gate import decisions, parse_verdicts


def test_parse_verdicts_accepts_pass_and_unknown():
    text = '{"verdicts": {"ai": "PASS", "disaster": "UNKNOWN"}}'
    assert parse_verdicts(text, ["ai", "disaster"]) == {"ai": "PASS", "disaster": "UNKNOWN"}


def test_parse_verdicts_rejects_a_missing_goal_a_bad_label_and_unreadable_json():
    assert parse_verdicts('{"verdicts": {"ai": "PASS"}}', ["ai", "disaster"]) is None
    assert parse_verdicts('{"verdicts": {"ai": "BLOCK"}}', ["ai"]) is None
    assert parse_verdicts("not json", ["ai"]) is None


def test_decisions_map_pass_unknown_and_a_failed_call():
    assert decisions(["ai"], {"ai": "PASS"}) == {"ai": ("held", "title")}
    assert decisions(["ai"], {"ai": "UNKNOWN"}) == {"ai": ("thin", "material")}
    assert decisions(["ai", "pv"], None) == {
        "ai": ("thin", "material"),
        "pv": ("thin", "material"),
    }
