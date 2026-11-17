from news_board.geo import match_country


def test_one_country_in_the_title_is_kept():
    assert match_country("Floods spread across Texas") == "US"
    assert match_country("法国南部暴雨") == "FR"


def test_two_countries_stay_unresolved():
    assert match_country("Brazil and France open talks") == "UN"


def test_a_longer_name_wins_over_the_shorter_one_inside_it():
    assert match_country("Floods in South Sudan") == "SS"
    assert match_country("Quake in Papua New Guinea") == "PG"
    assert match_country("尼日利亚多地停电") == "NG"


def test_bare_letter_codes_are_not_scanned():
    assert match_country("IN NO time") == "UN"


def test_a_trailing_publisher_is_not_a_country():
    assert match_country("Quake in Texas - Reuters") == "US"
    assert match_country("Markets wobble - France 24") == "UN"
