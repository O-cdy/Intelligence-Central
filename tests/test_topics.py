from news_board.topics import match_title


def test_exclusion_beats_a_topic_term():
    catalog = [
        {"id": "outage", "terms": ["停电", "power outage"]},
        {"id": "war", "terms": ["airstrike"]},
    ]
    assert match_title("A recipe for a power outage", catalog) == []
    assert match_title("食谱：家里停电了", catalog) == []
    assert match_title("Company strikes deal on power", catalog) == []


def test_short_english_word_needs_a_boundary():
    catalog = [{"id": "extreme_weather", "terms": ["flood"]}]
    assert match_title("Flooding warning", catalog) == []
    assert match_title("A flood warning", catalog) == ["extreme_weather"]
    assert match_title("The war continues", [{"id": "war", "terms": ["airstrike"]}]) == []


def test_publisher_tail_is_not_part_of_the_title():
    catalog = [{"id": "war", "terms": ["airstrike"]}]
    assert match_title("Airstrike near the port - Reuters", catalog) == ["war"]


def test_several_topics_can_match():
    catalog = [
        {"id": "extreme_weather", "terms": ["flood"]},
        {"id": "war", "terms": ["airstrike"]},
    ]
    assert match_title("Flood follows the airstrike", catalog) == [
        "extreme_weather",
        "war",
    ]
