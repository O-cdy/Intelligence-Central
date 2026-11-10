from datetime import datetime
from zoneinfo import ZoneInfo

from news_board.schedule import slot_for

SHANGHAI = ZoneInfo("Asia/Shanghai")


def test_daily_waits_until_the_clock_and_then_uses_the_date():
    early = datetime(2026, 11, 10, 7, 59, tzinfo=SHANGHAI)
    due = datetime(2026, 11, 10, 8, 0, tzinfo=SHANGHAI)
    schedule = {"freq": "daily", "time": "08:00"}
    assert slot_for(schedule, early) is None
    assert slot_for(schedule, due) == "2026-11-10"


def test_weekdays_skip_saturday_and_hourly_uses_the_hour():
    saturday = datetime(2026, 11, 14, 9, 0, tzinfo=SHANGHAI)
    monday = datetime(2026, 11, 16, 8, 5, tzinfo=SHANGHAI)
    hour = datetime(2026, 11, 10, 10, 7, tzinfo=SHANGHAI)
    assert slot_for({"freq": "weekdays", "time": "08:00"}, saturday) is None
    assert slot_for({"freq": "weekdays", "time": "08:00"}, monday) == "2026-11-16"
    assert slot_for({"freq": "hourly", "minute": 5}, hour) == "2026-11-10T10"
    assert slot_for({"freq": "hourly", "minute": 5}, hour.replace(minute=4)) is None
