# 定时轮询落地计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 用户在控制台里维护任务计划，控制台进程到点自行轮询，不要求用户打开任务计划程序。

**Architecture:** 计划存在 `var/overlay.json`。到期判断是纯函数。到点后调用现有 `poll.execute`，只是多了源范围和触发方式。控制台进程里的后台循环负责检查；「登录后自动运行」由产品写入 Windows 启动目录。已成功的解析不重算。同一时刻仍只有一次抓取。

**Tech Stack:** Python 3.11、stdlib `http.server` 与 `threading`、SQLite、pytest、现有 `news_board` 包。不新增依赖。

日期：2026-11-10

行为以本文为准。实现时同步改 `prd.md`、`design.md`、`config.md`、`ui.md`、`api.md`、`db.md` 和 `DEVLOG.md`。不改旧测试报告的结论。不修改老项目的计划任务「每日灾害新闻推送」。不做钉钉、预警源、网页列表和 cron 自由输入。

---

## 已定边界

- 启动 `python -m news_board admin` 后，定时就生效。关掉浏览器不影响。关掉进程则不再到点执行。
- 出厂计划「每日轮询」：每天北京时间 08:00，范围是全部启用中的源。`tasks` 为 `null` 时使用这条，不改 `config.yaml`。
- 日程只有三种：`daily`、`weekdays`、`hourly`。时区用 `config.yaml` 的 `timezone`，界面写北京时间。
- 源范围 `all_enabled` 会纳入以后新增且启用的源。`selected` 只跑列出的 id，新源不自动加入。
- 停用保留计划。删除只去掉计划，不删源，不删新闻。
- 任务类型按 `tasks` 登记。这一期只登记 `poll`。不认识的类型只让该计划这一档失败。
- 错过 08:00 后，进程起来时补跑这一档，且只补一次。锁被占用时不消耗这一档，下一轮再试。
- 页头「立即抓取」仍是全部启用中的源，不挂在某条计划上。它和定时共用同一把运行锁，忙时马上返回「上一次还在跑」。
- 「登录后自动运行」默认开。产品写 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\news-board-admin.cmd`，用当前解释器旁的 `pythonw.exe`。用户不接触任务计划程序。

计划记录：

```json
{
  "id": "daily",
  "name": "每日轮询",
  "kind": "poll",
  "enabled": true,
  "schedule": {"freq": "daily", "time": "08:00"},
  "scope": {"mode": "all_enabled", "feed_ids": []}
}
```

`hourly` 使用 `{"freq": "hourly", "minute": 0}`。`weekdays` 使用 `time`，周一到周五。

---

### Task 1: 到期判断

**Files:**
- Create: `src/news_board/schedule.py`
- Test: `tests/test_schedule.py`

**Step 1: Write the failing test**

```python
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
```

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py -q`

Expected: FAIL，`news_board.schedule` 不存在。

**Step 3: Write minimal implementation**

`slot_for(schedule, local)`：`daily` 和 `weekdays` 在本地时间达到 `HH:MM` 后返回 `YYYY-MM-DD`。`weekdays` 在周六、周日返回 `None`。`hourly` 在分钟达到 `minute` 后返回 `YYYY-MM-DDTHH`。未到点返回 `None`。不做网络、不读文件。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py -q`

Expected: PASS

**Step 5: Commit**

```powershell
git add src/news_board/schedule.py tests/test_schedule.py
git commit -m "Decide when a saved poll plan is due."
```

---

### Task 2: 计划的保存和出厂默认

**Files:**
- Modify: `src/news_board/overlay.py`
- Modify: `tests/test_admin.py`
- Create: `src/news_board/jobs.py`

`jobs.py` 只登记任务类型。`PollJob` 的 `kind` 是 `poll`，`label` 是「轮询」。`get_job` 找不到时抛 `UnknownJob`，消息是「还没有这个任务类型：{kind}」。

`load_overlay` 必须原样带回 `tasks`。漏掉这个字段时，下一次保存源或模型会把计划写丢。`tasks` 为 `null` 或不存在时，`task_rows` 返回出厂的「每日轮询」。已有列表时按记录返回，缺省 `kind` 视为 `poll`。

校验：名称为空、日程不合法、范围不是 `all_enabled` 或 `selected`、类型未登记，都抛 `OverlayError`，中文原因分别是「名称不能为空」「日程无效」「源范围无效」和未知类型那句。`selected` 允许留下已经不在源列表中的 id。

新增 `add_task`、`update_task`、`disable_task`、`delete_task`。新建默认启用。编号由名称生成，并避开已有 id。

**Step 1: Write the failing test**

在 `tests/test_schedule.py` 增加：没有 overlay 时 `task_rows` 的第一条是 `daily` / `每日轮询` / `poll` / 每天 `08:00` / `all_enabled`。保存一条工作日计划后再读回来。`get_job("digest")` 抛 `UnknownJob`。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py -q`

Expected: FAIL，`task_rows` 或 `jobs` 不存在。

**Step 3: Write minimal implementation**

按上面的记录和校验实现。`save_overlay` 继续写调用者给出的整个字典，因此所有现有的读取路径都要保留 `tasks`。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py tests/test_admin.py -q`

Expected: PASS。现有的源和模型保存不能丢掉 `tasks`。

**Step 5: Commit**

```powershell
git add src/news_board/overlay.py src/news_board/jobs.py tests/test_schedule.py
git commit -m "Store poll plans beside feeds and models."
```

---

### Task 3: 运行记录升级到第 2 版

**Files:**
- Modify: `src/news_board/store.py`
- Modify: `tests/test_config_store.py`

现有库的 `schema_meta.version` 是 1，`init_db` 会拒绝其他版本。升级时追加列，不重建表，不删除新闻。

```sql
ALTER TABLE poll_runs ADD COLUMN task_id TEXT NOT NULL DEFAULT '';
ALTER TABLE poll_runs ADD COLUMN trigger TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS task_fires (
    task_id TEXT NOT NULL,
    slot TEXT NOT NULL,
    started_at TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (task_id, slot)
);
```

新库直接成为第 2 版。第 1 版打开后升到第 2 版。其他版本仍然拒绝。

`start_run(conn, now, *, task_id="", trigger="")` 写入这两列。`finish_run` 保持原样。新增 `has_fire(conn, task_id, slot)`、`begin_fire(...)`、`finish_fire(...)`。`list_recent_runs(conn, limit=8)` 返回最近运行和对应的 `poll_run_feeds`。

**Step 1: Write the failing test**

把 `tests/test_config_store.py` 里的版本断言改为 2。另写一个测试：手工建第 1 版库并插入一条 `poll_runs`，再 `init_db`，版本变为 2，旧行还在，新列为空字符串。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_config_store.py -q`

Expected: FAIL，版本仍是 1。

**Step 3: Write minimal implementation**

`init_db` 在建表后调用迁移。迁移用 `PRAGMA table_info` 判断列是否已在，避免重复 `ALTER`。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_config_store.py tests/test_poll.py -q`

Expected: PASS。旧的轮询测试不用填写新列。

**Step 5: Commit**

```powershell
git add src/news_board/store.py tests/test_config_store.py
git commit -m "Remember which plan started a poll."
```

---

### Task 4: 轮询接受源范围

**Files:**
- Modify: `src/news_board/poll.py`
- Modify: `tests/test_poll.py`

`execute` 增加 `only_feed_ids: set[str] | None = None`、`task_id: str = ""`、`trigger: str = ""`。`None` 表示所有启用中的源。传入集合时，不在集合里的源跳过，停用的源也跳过。跳过的源不写 `poll_run_feeds`。

`start_run` 带上 `task_id` 和 `trigger`。命令行 `python -m news_board poll` 保持现状：全部启用中的源，`task_id` 为空，`trigger` 为 `manual`。

**Step 1: Write the failing test**

复制 `test_unknown_source_type_fails_only_that_feed` 的假网络。两个源都启用，`only_feed_ids={"b"}`。结束后只有源 B 有条目，`failed_feeds` 为空，`poll_runs.task_id` 是 `daily`，`trigger` 是 `schedule`。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_poll.py::test_poll_can_limit_itself_to_selected_feeds -q`

Expected: FAIL，`execute` 不接受 `only_feed_ids`。

**Step 3: Write minimal implementation**

在现有源循环里加过滤，并把新参数传给 `start_run`。不改抓取、模型和成功条目跳过的逻辑。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_poll.py -q`

Expected: PASS

**Step 5: Commit**

```powershell
git add src/news_board/poll.py tests/test_poll.py
git commit -m "Let one poll run a selected set of feeds."
```

---

### Task 5: 到点执行一次

**Files:**
- Create: `src/news_board/tick.py`
- Modify: `tests/test_schedule.py`

`tick(root, now, *, client, environ)` 读取配置和计划。对每条启用的计划：

1. 用 `ZoneInfo(config.timezone)` 把 `now` 转成本地时间。
2. `slot_for` 返回空则跳过。
3. `has_fire` 已有这一档则跳过。
4. 类型未登记时写入 `task_fires`，状态 `failed`，错误是未知类型那句，然后继续下一条。
5. `poll` 类型调用 `execute`。范围是 `all_enabled` 时 `only_feed_ids=None`；`selected` 时传入 id 集合。`trigger` 为 `schedule`。
6. 先占锁再 `begin_fire`。遇到 `LockHeld` 时不写 `task_fires`，返回 `{"ok": True, "skipped": True}`。
7. 运行结束后 `finish_fire`，状态与 `poll_runs` 一致。

`now` 由调用者传入，测试不读系统时间。`client` 使用测试里的 `FakeNet`。

**Step 1: Write the failing test**

同一天 07:59 调用 `tick` 不产生条目。08:00 调用一次产生条目并写入 slot `2026-11-10`。同一档再调用一次，模型请求数不增加。预先占住 `var/poll.lock` 时，08:00 的调用不写 `task_fires`。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py::test_tick_runs_a_due_plan_once -q`

Expected: FAIL，`tick` 不存在。

**Step 3: Write minimal implementation**

`tick` 自己不解析 RSS。它只决定该不该调用 `execute`。日志里不写密钥。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py -q`

Expected: PASS

**Step 5: Commit**

```powershell
git add src/news_board/tick.py tests/test_schedule.py
git commit -m "Run a due plan once and retry when the lock is busy."
```

---

### Task 6: 进程内定时和开机启动

**Files:**
- Create: `src/news_board/runner.py`
- Modify: `src/news_board/admin.py`
- Test: `tests/test_schedule.py`

`Runner` 持有一把进程内的锁。`start(kind, task_id)` 已经在跑时抛出中文 `OverlayError`「上一次还在跑」。否则启动守护线程执行 `tick` 或一次手动 `execute`。`snapshot()` 返回 `running`、`message`。

`admin.main` 在 `serve_forever` 前创建 `Runner` 和调度线程。调度线程启动后先立即 `tick` 一次，之后每 30 秒一次。`KeyboardInterrupt` 时停止线程并关闭服务器。

`launch.py` 提供 `apply_login_launch(root, enabled, startup_dir)`。打开时写入 `news-board-admin.cmd`：进入仓库目录，用 `pythonw.exe` 运行 `-m news_board admin`。关掉时删除这个文件。`settings.launch_at_login` 缺省视为 `true`。只有 `admin.main` 把真实启动目录传进去。测试传入临时目录。

**Step 1: Write the failing test**

`Runner.start` 连续两次，第二次消息是「上一次还在跑」。`apply_login_launch` 在临时目录写出 cmd，内容含仓库路径和 `pythonw.exe`；关掉后文件消失。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py::test_runner_rejects_a_second_poll -q`

Expected: FAIL

**Step 3: Write minimal implementation**

手动运行和定时运行都走 `Runner`。不要在 HTTP 请求线程里同步执行整轮抓取。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_schedule.py -q`

Expected: PASS

**Step 5: Commit**

```powershell
git add src/news_board/runner.py src/news_board/launch.py src/news_board/admin.py tests/test_schedule.py
git commit -m "Keep scheduled polling inside the running console."
```

---

### Task 7: 控制台接口

**Files:**
- Modify: `src/news_board/admin.py`
- Modify: `tests/test_admin.py`

`state()` 增加：

- `tasks`：计划列表，每条带 `next_text` 和最近一档的状态。
- `job_types`：`[{"kind": "poll", "label": "轮询"}]`。
- `launch_at_login`：布尔值。
- `poll_status`：`Runner.snapshot()`。
- `runs`：最近 8 次，含每个源的状态、错误和条数。

路由：

| 路径 | 行为 |
|---|---|
| `POST /api/tasks` | 新建 |
| `POST /api/tasks/update` | 修改名称、日程、范围、启用 |
| `POST /api/tasks/disable` | 停用 |
| `POST /api/tasks/delete` | 删除计划 |
| `POST /api/tasks/run` | 按该计划的范围立即跑 |
| `POST /api/launch` | `{enabled: true/false}`，并调用 `apply_login_launch` |
| `POST /api/poll` | 全部启用中的源，立即跑 |

忙时这三个运行入口都返回「上一次还在跑」，不等待上一轮结束。

**Step 1: Write the failing test**

用现有 `AdminApp` 夹具。`state()["tasks"][0]["name"]` 是「每日轮询」。添加一条每小时计划后再读到它。删除后列表不再有它。`launch_at_login` 缺省为 `true`。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_admin.py::test_task_plan_round_trip -q`

Expected: FAIL，`state` 没有 `tasks`。

**Step 3: Write minimal implementation**

保存计划时走 Task 2 的校验。运行入口只负责让 `Runner` 开始，接口马上返回「已开始抓取」。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_admin.py -q`

Expected: PASS

**Step 5: Commit**

```powershell
git add src/news_board/admin.py tests/test_admin.py
git commit -m "Expose poll plans on the local console."
```

---

### Task 8: 控制台页面

**Files:**
- Modify: `templates/admin.html`
- Modify: `tests/test_admin.py`

在订阅源和模型之间加「任务」一节。右侧是条数和「新建」。列表一行一条：名称、类型、日程、源范围、启用状态、下次运行、最近结果。操作是编辑、立即运行、停用或重新启用、删除。停用和删除沿用订阅源的确认句式。

对话框字段：名称、类型、日程（每天一次、每个工作日、每小时一次）、时刻或分钟、源范围、指定源的勾选、编辑时的启用。按钮是取消和添加或保存。

任务区下方列出最近运行。页头「立即抓取」按下后显示「已开始抓取」，并每 3 秒读一次 `/api/state`，直到 `poll_status.running` 为假。

这一节写明：「定时随这个控制台进程运行。」开关文案是「登录后自动运行」。

页面测试增加「每日轮询」「登录后自动运行」「每个工作日」。浏览器检查时只打开新建对话框再取消，不保存、不停用、不删除。

**Step 1: Write the failing test**

`templates/admin.html` 包含上述三句文案，并且任务对话框的 id 是 `task-dialog`。

**Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_admin.py::test_admin_page_has_poll_button_and_no_external_script -q`

Expected: FAIL

**Step 3: Write minimal implementation**

沿用订阅源对话框的写法。脚本不引用外网。指定源的勾选来自当前 `feeds`。

**Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m ruff check src tests; .\.venv\Scripts\python.exe -m pytest -q`

Expected: ruff 通过，pytest 全部通过。

**Step 5: Commit**

```powershell
git add templates/admin.html tests/test_admin.py
git commit -m "Edit poll plans from the console."
```

---

### Task 9: 文档和本机确认

**Files:**
- Modify: `docs/prd.md`
- Modify: `docs/design.md`
- Modify: `docs/config.md`
- Modify: `docs/ui.md`
- Modify: `docs/api.md`
- Modify: `docs/db.md`
- Modify: `DEVLOG.md`

把「每天 08:00 由操作系统执行、用户自己改系统任务」改成：默认时刻仍是北京时间 08:00，由正在运行的控制台进程执行；开机启动由控制台的开关负责。`db.md` 写明第 2 版的两列和 `task_fires`。`api.md` 写明新的本机接口和「上一次还在跑」。

重启 `python -m news_board admin`。打开 http://127.0.0.1:8766 ，确认任务区有「每日轮询」，新建对话框能取消，现有源没有变化。不点击立即运行。8765 的看板预览保持不动。

DEVLOG 第一行写当时的 UTC 时间。提交文档时不要加入 `var/`。

```powershell
git add docs/prd.md docs/design.md docs/config.md docs/ui.md docs/api.md docs/db.md DEVLOG.md
git commit -m "Document scheduled polling as part of the console."
```

---

## 先不做

不登记轮询以外的任务类型。不提供 cron 文本框。不把计划写进静态看板。不按错过的每一天逐日补抓。不并行抓取。不重跑 `status=ok` 的文章。不改老项目 9:35 的推送任务。
