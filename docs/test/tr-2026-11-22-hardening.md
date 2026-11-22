# 测试执行记录：导出窗口 + 三项加固（2026-11-22）

## 范围

- 测试卫生：test_config_store.py 两个 fixture 用例改 tmp_path。
- 导出窗口：board.export_days（默认 30），build_snapshot 裁剪，poll 传参，board.html「全部（近 N 日）」文案。
- 残留 poll.lock 自动恢复（死进程清理重试一次）。
- 控制台 Ctrl+C 先 request_stop 再退出。
- URL 协议白名单（http 入口 + 重定向、feeds 条目过滤、阅读页链接守卫）。

## 命令与结果

| 命令 | 结果 |
|---|---|
| `.venv/Scripts/python -m pytest -q`（改动前基线） | 102 passed，var/ 无新增 |
| `.venv/Scripts/python -m pytest -q`（全部改动后） | 118 passed |
| `.venv/Scripts/python -m ruff check .` | All checks passed |
| dry-run：只读连接取 list_board_records → build_snapshot(export_days=30) → write_board 到系统临时目录 | 13973/14877 条；HTML 38.2MB、JSON 43.1MB（现网 HTML 43MB） |

## 新增用例（16）

- test_render_data：窗口丢旧留新、无日期按入库时间兜底、三时间全空保留；更新时间兜底且发布时间优先；不传 export_days 全保留。
- test_config_store：export_days 缺省 30、覆盖 14、非法值 ConfigError。
- test_poll：execute 只裁导出不删库；死 pid 锁回收、活 pid 锁拒绝、无效内容锁拒绝。
- test_admin：_stop_for_exit 忙碌时置 stopping、空闲时不抛。
- test_http（新文件）：file/ftp/javascript 入口拒绝；_SafeRedirect 拒 file/ftp、放行 https。
- test_feeds_extract：RSS javascript: 链接条目丢弃；Atom data: 链接条目丢弃。
- test_render_html：allWindow 文案与 export_days 字段；模板 sourceLink 协议守卫。

## 只读核验（项0）

sqlite `mode=ro` 两次独立查询一致：default/storage 两目标 feed_ids 均恰好 17 个试点源；无 enabled 空列表目标；daily/2026-11-22 已 fire（partial，00:00:19Z）；items 14877、启用源 540、无日期 52。

## 未做与取舍

- 未跑真实轮询、未重写现网 var/board.html（下次正常轮询自然生效；手动「立即抓取」会耗储能任务模型额度，由用户决定）。
- 窗口当下仅减约 6%（库龄约两周），封顶随库龄生效。
- 锁恢复接受 PID 复用与微秒级 TOCTOU 的保守误判；Ctrl+C 不加超时与强退。
- sourceLink 守卫为浏览器运行时行为，静态测试只断言守卫存在；可在 dry-run 页面人工点验。
- 未提交 git，改动留在工作树由用户审阅。