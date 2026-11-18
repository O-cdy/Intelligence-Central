import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from tests.test_poll import (
    ARTICLE,
    FEED_A,
    FEED_B,
    MODEL,
    FakeNet,
    article,
    envelope,
    rss,
)

from news_board.admin import AdminApp, schedule_loop
from news_board.config import load_config
from news_board.jobs import PollJob, UnknownJob, get_job
from news_board.launch import apply_login_launch, launch_at_login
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
    write_model_key,
)
from news_board.runner import Runner, idle_snapshot
from news_board.schedule import slot_for
from news_board.store import connect
from news_board.tick import tick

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


def _point_paths(text: str, root: Path) -> str:
    targets = {
        "database": root / "var" / "board.sqlite",
        "board": root / "var" / "board.html",
        "logs": root / "var" / "logs",
        "lock": root / "var" / "poll.lock",
    }
    lines = []
    for line in text.splitlines():
        replaced = False
        for key, target in targets.items():
            prefix = f"  {key}: "
            if line.startswith(prefix):
                lines.append(f'{prefix}"{target.as_posix()}"')
                replaced = True
                break
        if not replaced:
            lines.append(line)
    return "\n".join(lines) + "\n"


def _scheduled_root(root: Path) -> Path:
    root.mkdir(parents=True)
    text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    (root / "config.yaml").write_text(_point_paths(text, root), encoding="utf-8")
    shutil.copytree(ROOT / "prompts", root / "prompts")
    (root / "templates").mkdir()
    shutil.copy(ROOT / "templates" / "board.html", root / "templates" / "board.html")
    save_overlay(
        root,
        {
            "feeds": [
                {"id": "a", "name": "源A", "url": FEED_A, "enabled": True, "kind": "rss"},
                {"id": "b", "name": "源B", "url": FEED_B, "enabled": True, "kind": "rss"},
            ],
            "settings": {},
            "prompts": {},
            "endpoints": None,
            "tasks": None,
        },
    )
    write_model_key(root, "default", "test-key")
    return root


def _rows(root: Path, table: str) -> list:
    database = root / "var" / "board.sqlite"
    if not database.is_file():
        return []
    conn = connect(database)
    try:
        found = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        if found is None:
            return []
        return list(conn.execute(f"SELECT * FROM {table}"))
    finally:
        conn.close()


def test_tick_runs_a_due_plan_once(tmp_path: Path):
    other = "https://example.com/flood"
    root = _scheduled_root(tmp_path / "open")
    net = FakeNet(
        {
            FEED_A: (200, rss(ARTICLE)),
            FEED_B: (200, rss(other, title="Flood closes roads")),
            ARTICLE: (200, article()),
            other: (200, article()),
        },
        envelope(MODEL),
    )
    env = {"NEWSBOARD_NEWAPI_API_KEY": "test-key"}
    early = tick(root, "2026-11-09T23:59:00Z", client=net, environ=env)
    assert early == {"ok": True, "skipped": False}
    assert _rows(root, "items") == []
    assert net.gets == []
    assert net.posts == []
    from news_board.store import init_db

    conn = connect(root / "var" / "board.sqlite")
    init_db(conn)
    conn.execute("UPDATE goals SET read_with_model = 1")
    conn.commit()
    conn.close()

    due = tick(root, "2026-11-10T00:00:00Z", client=net, environ=env)
    assert due == {"ok": True, "skipped": False}
    assert len(_rows(root, "items")) == 2
    fires = _rows(root, "task_fires")
    assert [(row["task_id"], row["slot"], row["status"]) for row in fires] == [
        ("daily", "2026-11-10", "ok")
    ]
    runs = _rows(root, "poll_runs")
    assert [(row["task_id"], row["trigger"], row["started_at"], row["status"]) for row in runs] == [
        ("daily", "schedule", "2026-11-10T00:00:00Z", "ok")
    ]
    posts = len(net.posts)
    feed_gets = [url for url in net.gets if url in {FEED_A, FEED_B}]
    assert posts == 4
    assert feed_gets == [FEED_A, FEED_B]
    assert not (root / "var" / "poll.lock").exists()

    again = tick(root, "2026-11-10T00:00:00Z", client=net, environ=env)
    assert again == {"ok": True, "skipped": False}
    assert len(net.posts) == posts
    assert [url for url in net.gets if url in {FEED_A, FEED_B}] == feed_gets
    assert len(_rows(root, "items")) == 2

    locked = _scheduled_root(tmp_path / "locked")
    lock = load_config(locked / "config.yaml").lock
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("busy\n", encoding="utf-8")
    held_net = FakeNet(
        {FEED_A: (200, rss(ARTICLE)), FEED_B: (200, rss(other))},
        envelope(MODEL),
    )
    held = tick(locked, "2026-11-10T00:00:00Z", client=held_net, environ=env)
    assert held == {"ok": True, "skipped": True}
    assert _rows(locked, "task_fires") == []
    assert held_net.gets == []
    assert lock.is_file()


def test_runner_rejects_a_second_poll():
    started = threading.Event()
    release = threading.Event()
    caller = threading.get_ident()
    worker_ident = []

    def worker(kind, task_id=""):
        worker_ident.append(threading.get_ident())
        started.set()
        release.wait(5)

    runner = Runner(worker)
    try:
        runner.start("poll")
        assert runner.snapshot()["running"] is True
        assert started.wait(2)
        assert worker_ident[0] != caller
        with pytest.raises(OverlayError) as caught:
            runner.start("tick", "daily")
        assert str(caught.value) == "上一次还在跑"
        assert runner.snapshot()["running"] is True
    finally:
        release.set()
    deadline = time.monotonic() + 2
    while runner.snapshot()["running"] and time.monotonic() < deadline:
        time.sleep(0.01)
    assert runner.snapshot()["running"] is False


def test_request_stop_waits_until_a_job_is_running():
    with pytest.raises(OverlayError, match="现在没有在抓取"):
        Runner(lambda kind, task_id="": None).request_stop()


def test_request_stop_keeps_the_pause_once_the_job_reports_it():
    started = threading.Event()
    release = threading.Event()

    def worker(kind, task_id=""):
        started.set()
        release.wait(5)
        runner.report({"step": "已暂停"})

    runner = Runner(worker)
    runner.start("poll")
    assert started.wait(2)
    runner.request_stop()
    assert runner.snapshot()["stopping"] is True
    assert runner.snapshot()["message"] == "这一条结束后暂停"
    release.set()
    runner.join(2)
    done = runner.snapshot()
    assert done["running"] is False
    assert done["stopping"] is False
    assert done["message"] == "已暂停"


def test_runner_join_waits_until_the_worker_finishes():
    started = threading.Event()
    release = threading.Event()
    order = []

    def worker(kind, task_id=""):
        started.set()
        release.wait(5)
        order.append("finished")

    runner = Runner(worker)
    runner.start("poll")
    assert started.wait(2)
    worker_thread = runner.thread
    assert worker_thread is not None
    assert worker_thread.daemon is False
    assert worker_thread.is_alive()
    joined = threading.Event()

    def wait_for_worker():
        runner.join()
        order.append("joined")
        joined.set()

    waiter = threading.Thread(target=wait_for_worker)
    waiter.start()
    try:
        assert not joined.wait(0.2)
        assert order == []
        release.set()
        assert joined.wait(2)
        assert order == ["finished", "joined"]
        assert not worker_thread.is_alive()
    finally:
        release.set()
        waiter.join(2)


def test_runner_clears_the_flag_when_the_worker_raises():
    def worker(kind, task_id=""):
        raise RuntimeError("broken")

    runner = Runner(worker)
    runner.start("poll")
    deadline = time.monotonic() + 2
    while runner.snapshot()["running"] and time.monotonic() < deadline:
        time.sleep(0.01)
    shot = runner.snapshot()
    assert shot["running"] is False
    assert shot["message"] == "broken"


def test_login_launch_writes_then_removes_the_startup_command(tmp_path: Path):
    root = tmp_path / "repo"
    root.mkdir()
    startup = tmp_path / "startup"
    apply_login_launch(root, True, startup)
    script = startup / "news-board-admin.cmd"
    text = script.read_text(encoding="utf-8")
    assert str(root) in text
    assert "pythonw.exe" in text
    assert "cd /d" in text
    assert "-m news_board admin" in text
    apply_login_launch(root, False, startup)
    assert not script.exists()
    apply_login_launch(root, False, startup)


def test_missing_launch_at_login_reads_as_true():
    assert launch_at_login({}) is True
    assert launch_at_login({"settings": {}}) is True
    assert launch_at_login({"settings": {"timeout_seconds": 30}}) is True
    assert launch_at_login({"settings": {"launch_at_login": False}}) is False
    assert launch_at_login({"settings": {"launch_at_login": True}}) is True


def test_wait_runs_the_worker_on_the_calling_thread():
    seen = {}

    def worker(kind, task_id=""):
        seen["ident"] = threading.get_ident()
        seen["kind"] = kind
        seen["task_id"] = task_id

    runner = Runner(worker)
    runner.start("tick", "daily", wait=True)
    assert seen == {
        "ident": threading.get_ident(),
        "kind": "tick",
        "task_id": "daily",
    }
    assert runner.snapshot() == idle_snapshot()


def test_schedule_loop_ticks_immediately_and_survives_errors():
    calls = []
    stop = threading.Event()

    class Gate:
        def start(self, kind, task_id="", *, wait=False):
            calls.append((kind, task_id, wait, threading.get_ident()))
            if len(calls) == 1:
                raise OverlayError("上一次还在跑")
            if len(calls) == 2:
                raise RuntimeError("tick failed")
            stop.set()

        def snapshot(self):
            return {"running": False, "message": ""}

    thread = threading.Thread(target=schedule_loop, args=(Gate(), stop, 0.01), daemon=True)
    thread.start()
    assert stop.wait(2)
    thread.join(2)
    assert not thread.is_alive()
    assert [item[0] for item in calls] == ["tick", "tick", "tick"]
    assert [item[2] for item in calls] == [True, True, True]
    assert len({item[3] for item in calls}) == 1
    assert calls[0][3] != threading.get_ident()


def test_admin_tick_uses_a_utc_timestamp(tmp_path: Path, monkeypatch):
    root = tmp_path / "board"
    (root / "templates").mkdir(parents=True)
    shutil.copy(ROOT / "config.yaml", root / "config.yaml")
    shutil.copy(ROOT / "templates" / "admin.html", root / "templates" / "admin.html")
    seen = {}

    def fake_tick(board, now, *, client, environ, progress=None, should_stop=None):
        seen["root"] = Path(board)
        seen["now"] = now
        seen["has_client"] = client is not None
        seen["environ"] = environ
        seen["progress"] = progress
        seen["should_stop"] = should_stop

    monkeypatch.setattr("news_board.admin.tick", fake_tick)
    monkeypatch.setattr("news_board.admin.utc_now", lambda: "2026-11-10T00:00:00Z")
    app = AdminApp(root)
    app.runner.start("tick", wait=True)
    assert seen["root"] == root
    assert seen["now"] == "2026-11-10T00:00:00Z"
    assert seen["now"].endswith("Z")
    assert seen["has_client"] is True
    assert isinstance(seen["environ"], dict)
    assert callable(seen["progress"])
    assert callable(seen["should_stop"])
    assert app.runner.snapshot() == idle_snapshot()
