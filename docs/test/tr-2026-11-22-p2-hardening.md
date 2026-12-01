# 测试执行记录：P2 加固（门卫 + 体积上限 + XML 防护）（2026-11-22）

## 范围

- 件1：控制台 Origin/Host 门卫。`request_allowed` 校验 Host 必须是 `127.0.0.1:端口` 或 `localhost:端口`；带 Origin 时必须同源；GET/POST 入口先查，不满足回 403。
- 件2：`http.max_response_bytes`（可选，默认 10000000）。`exchange` 按上限读响应，gzip/deflate 用 `decompressobj` 带上限解压，超限或流不完整都算 HttpFailure；HTTPError 的错误体也截断到上限。poll 与 admin 的三个客户端工厂都传配置值。
- 件3：`parse_rss` 解析前查序言，带 DTD/实体声明整份拒绝（ValueError，该源失败其他源继续）。只查序言，正文 CDATA 里的 `<!DOCTYPE` 字样不误伤；UTF-16 BOM 先剥再查。

## 命令与结果

| 命令 | 结果 |
|---|---|
| `.venv/Scripts/python -m pytest -q` | 135 passed（123 + 新增 12） |
| `.venv/Scripts/python -m ruff check .` | All checks passed |
| 杀旧控制台 PID 32964（stdout 管道已断、请求空回复的僵进程），起新代码控制台 | 8766 正常，state ok、running 假、未补跑 |
| `curl -H "Host: evil.com:8766" /api/state` | 403「只接受本机控制台页面的请求」 |
| `curl -H "Origin: http://evil.com" /api/state` | 403 同上 |
| `curl -X POST -H "Origin: null" /api/poll` | 403，门卫先于路由，未触发抓取 |
| `curl -H "Origin: http://127.0.0.1:8766" /` | 200，同源放行 |

## 新增用例（12）

- test_http（5）：超上限失败、恰在上限放行、gzip 炸弹解压中截断、正常 gzip 往返、截断 gzip 失败。
- test_feeds_extract（4）：带 DTD 订阅拒绝、billion-laughs 样本解析前拒绝、CDATA 含 `<!DOCTYPE html>` 不误伤、UTF-16 带 DTD 拒绝。
- test_admin（2）：`request_allowed` 各组合；本机回环起临时服务端到端验证错误 Host/跨站 Origin/null Origin 403、正确 Host 与同源 Origin 200（POST 探针用不存在的路径，任何分支都无副作用）。
- test_config_store（1）：`max_response_bytes` 缺省 10000000、覆盖、非法值 ConfigError。

## 过程记录

- 首跑 1 失败：UTF-16 用例里 BOM 字节没剥掉导致序言匹配不上；改为剥 BOM 后通过。另修两处超长行。
- 现网控制台重启原因：旧进程是上一会话后台任务残留，stdout 管道断裂后每个请求写日志报错、回空响应。重启前确认无 poll.lock、daily/2026-11-22 已 fire，不会补跑耗额度。

## 未做与取舍

- 门卫只查 Host 与 Origin，不加 token/密码：控制台仍只绑 127.0.0.1，这两项已挡住浏览器侧 CSRF/DNS rebinding；本机其它进程本来就能直接读文件，不在威胁模型内。
- DTD 防护覆盖带 BOM 的 UTF-16 与单字节编码；无 BOM 的 UTF-16 不符合 XML 规范，未处理。
- 未跑真实轮询、未改现网 var/ 业务文件、未提交 git。