# 测试执行记录：PRD 口径 + 跨平台诚实 + CI（2026-11-22）

## 范围

- 件A：PRD 承认综合新闻源（不接网页列表 / NewsNow / 预警专用源不变），design 同步口径，去掉「综合新闻源算新源类型」的旧说法。
- 件B：README 与 development 补 macOS / Linux 命令写法；「登录后自动运行」按平台诚实——state 新增 `login_launch_supported`，非 Windows 隐藏勾选框并写明仅 Windows 支持。ui、api、design、prd、tc 同批更新。
- 件C：新增 `.github/workflows/ci.yml`，push / PR 时在 Ubuntu 与 Windows、Python 3.11 与 3.13 上装 `.[dev]` 后跑 ruff + pytest。development 补一句说明。

## 命令与结果

| 命令 | 结果 |
|---|---|
| `.venv/Scripts/python -m pytest -q` | 123 passed（121 + 新增 2） |
| `.venv/Scripts/python -m ruff check .` | All checks passed |

## 新增用例（2，TC-CONSOLE-03）

- test_admin：monkeypatch `_startup_dir` 返回路径时 state 的 `login_launch_supported` 为真，返回 None 时为假。
- test_admin：模板含 `login_launch_supported` 与 `launch-unsupported` wiring。

## 未验证与说明

- CI 工作流本仓库尚无 git remote，未实际在 GitHub Actions 上运行；首次推送后生效。本机 Windows / Python 3.11 一格等价于本地 pytest + ruff 已通过；Ubuntu 格依赖测试的 POSIX 兼容（APPDATA 已 monkeypatch、路径全用 pathlib），推断可过，待首跑核实。
- 非 Windows 隐藏勾选框的浏览器实测未做（本机是 Windows，`_startup_dir` 恒有值）；以单元测试覆盖两个分支。
- 现网控制台仍跑旧代码，重启后才显示平台提示；今天 daily 档已 fire，重启不会补跑耗额度。本轮未重启。

## 未做与取舍

- LICENSE 用户选「暂不定」，未建；正文分片、控制台 Origin/Host 门卫、HTTP 体积上限 / XML 防护均未动，待用户拍板。
- 未跑真实轮询、未改现网 var/ 文件、未提交 git。