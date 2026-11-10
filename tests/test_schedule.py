import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from news_board.config import load_config
from news_board.jobs import PollJob, UnknownJob, get_job
from news_board.overlay import (
    OverlayError,
    add_feed,
    add_task,
    delete_task,
    disable_task,
    feed_rows,
    load_overlay,
    save_overlay,
    task_rows,
    update_task,
)
from news_board.schedule import slot_for

SHANGHAI = ZoneInfo("Asia/Shanghai")
ROOT = Path(__file__).resolve().parents[1]
DAILY = {"freq": "daily", "time": "08:00"}
ALL_ENABLED = {"mode": "all_enabled", "feed_ids": []}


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


def _root(tmp_path: Path):
    shutil.copy(ROOT / "config.yaml", tmp_path / "config.yaml")
    return load_config(tmp_path / "config.yaml"), tmp_path


def test_missing_overlay_uses_the_factory_plan_without_writing(tmp_path: Path):
    config, root = _root(tmp_path)
    overlay = load_overlay(root)
    row = task_rows(config, overlay)[0]
    assert row["id"] == "daily"
    assert row["name"] == "每日轮询"
    assert row["kind"] == "poll"
    assert row["enabled"] is True
    assert row["schedule"] == DAILY
    assert row["scope"] == ALL_ENABLED
    assert "timezone" not in row
    assert not (root / "var" / "overlay.json").exists()
    assert task_rows(config, {})[0]["id"] == "daily"
    assert task_rows(config, {"tasks": None})[0]["name"] == "每日轮询"
    assert task_rows(config, {"tasks": []}) == []


def test_saved_weekdays_plan_loads_with_the_same_schedule(tmp_path: Path):
    config, root = _root(tmp_path)
    overlay = load_overlay(root)
    schedule = {"freq": "weekdays", "time": "09:30"}
    scope = {"mode": "selected", "feed_ids": ["not-in-the-feed-list"]}
    tasks = add_task(
        task_rows(config, overlay),
        name="工作日轮询",
        schedule=schedule,
        scope=scope,
    )
    saved = next(row for row in tasks if row["name"] == "工作日轮询")
    assert saved["enabled"] is True
    assert saved["kind"] == "poll"
    assert saved["schedule"] == schedule
    assert saved["scope"] == scope
    overlay["tasks"] = tasks
    save_overlay(root, overlay)
    loaded = load_overlay(root)
    again = next(row for row in task_rows(config, loaded) if row["id"] == saved["id"])
    assert again["schedule"] == schedule
    assert again["scope"]["feed_ids"] == ["not-in-the-feed-list"]
    bare = {
        "id": "kept",
        "name": "旧计划",
        "schedule": DAILY,
        "scope": ALL_ENABLED,
    }
    save_overlay(root, {**loaded, "tasks": [bare]})
    raw = load_overlay(root)["tasks"]
    assert raw == [bare]
    normalized = task_rows(config, {"tasks": raw})[0]
    assert normalized["id"] == "kept"
    assert normalized["kind"] == "poll"
    assert normalized["enabled"] is True


def test_digest_is_not_a_registered_job():
    assert PollJob.kind == "poll"
    assert PollJob.label == "轮询"
    assert get_job("poll").label == "轮询"
    with pytest.raises(UnknownJob) as caught:
        get_job("digest")
    assert str(caught.value) == "还没有这个任务类型：digest"


def test_saving_an_unknown_kind_raises_overlay_error():
    rows = add_task([], name="早报", schedule=DAILY, scope=ALL_ENABLED)
    with pytest.raises(OverlayError) as caught:
        add_task(rows, name="摘要", schedule=DAILY, scope=ALL_ENABLED, kind="digest")
    assert str(caught.value) == "还没有这个任务类型：digest"
    with pytest.raises(OverlayError) as caught:
        update_task(
            rows,
            task_id=rows[0]["id"],
            name="早报",
            schedule=DAILY,
            scope=ALL_ENABLED,
            kind="digest",
        )
    assert str(caught.value) == "还没有这个任务类型：digest"
    with pytest.raises(OverlayError) as caught:
        add_task(rows, name="坏类型", schedule=DAILY, scope=ALL_ENABLED, kind=["digest"])
    assert str(caught.value) == "还没有这个任务类型：['digest']"


def test_empty_name_bad_clock_and_bad_scope_are_rejected(tmp_path: Path):
    config, root = _root(tmp_path)
    rows = task_rows(config, load_overlay(root))

    def attempt(**kwargs):
        payload = {
            "name": "早报",
            "schedule": DAILY,
            "scope": ALL_ENABLED,
        }
        payload.update(kwargs)
        add_task(rows, **payload)

    with pytest.raises(OverlayError) as caught:
        attempt(name="  ")
    assert str(caught.value) == "名称不能为空"
    with pytest.raises(OverlayError) as caught:
        attempt(schedule={"freq": "daily", "time": "25:00"})
    assert str(caught.value) == "日程无效"
    with pytest.raises(OverlayError) as caught:
        attempt(schedule={"freq": "hourly", "minute": 60})
    assert str(caught.value) == "日程无效"
    with pytest.raises(OverlayError) as caught:
        attempt(schedule={"freq": "hourly", "minute": "5"})
    assert str(caught.value) == "日程无效"
    with pytest.raises(OverlayError) as caught:
        attempt(scope={"mode": "all", "feed_ids": []})
    assert str(caught.value) == "源范围无效"
    save_overlay(
        root,
        {
            "feeds": None,
            "settings": {},
            "prompts": {},
            "endpoints": None,
            "tasks": {"freq": "daily"},
        },
    )
    with pytest.raises(OverlayError):
        load_overlay(root)


def test_feed_save_keeps_a_plan_added_from_the_factory_rows(tmp_path: Path):
    config, root = _root(tmp_path)
    overlay = load_overlay(root)
    schedule = {"freq": "hourly", "minute": 5}
    tasks = add_task(
        task_rows(config, overlay),
        name="Hourly check",
        schedule=schedule,
        scope=ALL_ENABLED,
    )
    overlay["tasks"] = tasks
    save_overlay(root, overlay)

    overlay = load_overlay(root)
    overlay["feeds"] = add_feed(
        feed_rows(config, overlay),
        name="甲",
        url="https://alerts.example.com/atom",
    )
    save_overlay(root, overlay)

    loaded = load_overlay(root)
    found = next(row for row in task_rows(config, loaded) if row["name"] == "Hourly check")
    assert found["schedule"] == schedule
    assert found["id"] == "hourly_check"
    assert any(row["id"] == "daily" and row["name"] == "每日轮询" for row in loaded["tasks"])
    assert any(feed["name"] == "甲" for feed in loaded["feeds"])


def test_task_id_stays_while_name_schedule_and_enabled_change():
    tasks = add_task(
        [],
        name="!!!",
        schedule=DAILY,
        scope=ALL_ENABLED,
    )
    tasks = add_task(tasks, name="@@@", schedule=DAILY, scope=ALL_ENABLED)
    assert [row["id"] for row in tasks] == ["task", "task_2"]
    updated = update_task(
        tasks,
        task_id="task",
        name="改成每小时",
        kind="poll",
        schedule={"freq": "hourly", "minute": 15},
        scope={"mode": "selected", "feed_ids": ["gone"]},
        enabled=True,
    )
    assert updated[0]["id"] == "task"
    assert updated[0]["name"] == "改成每小时"
    assert updated[0]["schedule"] == {"freq": "hourly", "minute": 15}
    assert updated[0]["scope"] == {"mode": "selected", "feed_ids": ["gone"]}
    stopped = disable_task(updated, "task")
    assert stopped[0]["enabled"] is False
    assert stopped[0]["name"] == "改成每小时"
    assert stopped[0]["schedule"]["minute"] == 15
    assert stopped[1]["id"] == "task_2"
    removed = delete_task(stopped, "task")
    assert [row["id"] for row in removed] == ["task_2"]
    with pytest.raises(OverlayError) as caught:
        update_task(
            removed,
            task_id="missing",
            name="不存在",
            schedule=DAILY,
            scope=ALL_ENABLED,
        )
    assert str(caught.value) == "找不到这个任务"
    with pytest.raises(OverlayError) as caught:
        delete_task(removed, "missing")
    assert str(caught.value) == "找不到这个任务"
    with pytest.raises(OverlayError) as caught:
        disable_task(removed, "missing")
    assert str(caught.value) == "找不到这个任务"
