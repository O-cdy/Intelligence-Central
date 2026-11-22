# 测试执行记录：控制台护栏 + init_db 启动一次 + 进程重启（2026-11-22）

## 范围

- 件2：空名单目标任务可视二次确认（前端 confirm + 后端 `confirm_all_feeds` 强制），轮询警告日志。
- 件3：init_db 移到 `AdminApp.__init__` 一次，请求路径不再写库。
- 件1：杀旧控制台进程、重启 8766/8765，浏览器运行时验收上一轮加固与本轮护栏。

## 命令与结果

| 命令 | 结果 |
|---|---|
| `.venv/Scripts/python -m pytest -q` | 121 passed |
| `.venv/Scripts/python -m ruff check .` | All checks passed |
| `taskkill //PID 19060 //F` 后重启 admin 与 http.server | 8766/8765 均 LISTENING，curl 200 |
| `curl -X POST /api/goals`（enabled、空 feed_ids、无确认标记） | `ok:false`，文案「源名单为空，启用后每一轮会抓全部 540 个启用源……请二次确认后再保存」 |
| 探针后 `GET /api/state` | 任务仍只有默认任务、储能，未写入 |

## 新增用例（3）

- test_admin：空名单启用任务 save/update/enable 无标记拒绝、带标记放行；停用空名单与非空名单不拦。
- test_admin：monkeypatch init_db 后调 state() 不触发初始化。
- test_admin：模板含 confirm_all_feeds 与 allFeedsWarning wiring。

## 浏览器运行时验收

- 临时验证页（系统临时目录，2 条固定数据，export_days=30）：时间菜单显示「全部（近30日）」；`javascript:` 链接卡片无「查看原文」，正常卡片链接指向 https 原文。补上了上一轮 tr 里「sourceLink 守卫待人工点验」一项。
- 控制台（新代码）：任务页新建目标任务，源留空、启用默认勾选，点「添加」弹出确认「源名单为空，启用后每一轮会抓全部 540 个启用源，打开模型的任务还会消耗额度。确定继续吗？」。用 confirm 桩返回 false 拦截，未发出保存请求；对话框仍在，取消后任务列表不变。
- 现网阅读页 var/board.html 仍是旧导出（无 export_days），时间菜单显示「全部」属预期，下次正常轮询自然刷新。

## 未做与取舍

- 未跑真实轮询、未重写现网看板；手动「立即抓取」会耗储能任务模型额度，由用户决定。
- 护栏只放在 admin 编排层，store 与空名单=全部语义不动；未加新配置项或抽象。
- 未提交 git，改动留在工作树由用户审阅。