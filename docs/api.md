# 接口说明

日期：2026-11-09

第一阶段没有供看板调用的 HTTP 服务。打开 HTML 不需要联网。本文说明三份实际存在的约定：命令、NewAPI、模型返回的 JSON。报文以本文为准。调用时机见 `design.md`。

## 命令

```text
python -m news_board poll
```

| 退出码 | 含义 |
|---|---|
| 0 | 看板已写出。个别源失败也返回 0，失败记在 `poll_run_feeds` |
| 2 | 配置无效、锁被占用，或看板与数据库没有写完 |

没有其他子命令。不接受覆盖源地址、模型或密钥的命令行参数。运行参数来自 `config.yaml`，密钥来自环境变量。配置错误或无法取得轮询锁时退出码 2，不开始抓取。

调度每天 08:00（Asia/Shanghai）由操作系统执行这一条命令。手动执行同一条命令。

## 环境

变量名和默认接口根路径见 `config.md`。密钥为空时不发起模型请求，新条目仍入库，`analyses.status` 为 `unconfigured`，命令继续渲染看板。

## NewAPI

只使用聊天补全。

```text
POST {base}/chat/completions
Authorization: Bearer {key}
Content-Type: application/json
```

`base` 和 `key` 的来源见 `config.md`。请求体里的 model、temperature、max_tokens 取自 `config.yaml` 的 `newapi`，模型按该名单顺序尝试。报文形状以本文为准。

超时和 HTTP 429 对当前模型重试，次数为 `newapi.retry_limit`，然后换下一个。HTTP 400、401、403、404、503，以及响应表明模型不存在时，不重试，直接换下一个。名单用尽则该条 `analyses.status` 为 `failed`。

system 消息使用 `prompts/analyze.md`。user 消息只提供标题和正文，不改提示词里的评分规则。正文不存在时改为 RSS 摘要。送入长度不超过 `extract.max_chars`。提示词不写入日志和数据库。

响应只读取 `choices[0].message.content`。从中解析一个 JSON 对象。前后若有多余文字，先取出第一个完整对象；取不出或校验失败，按坏 JSON 处理。

## 模型 JSON

| 字段 | 类型 | 约束 |
|---|---|---|
| country_code | string | 两位大写字母，或 `UN` |
| title_zh | string | 非空 |
| summary_zh | string | 非空。页面上的要点速览。提示词建议两到四句，大约 80 到 160 字；校验只要求非空 |
| score | integer | 1 到 5 |
| reason | string | 可空 |
| storage_positive | boolean | 必填。页面是否展示、显示什么名字，由 `board.flag` 决定 |
| attributes | object | 可缺省。出现时只能是一层键值，值只能是字符串、数字或布尔 |

未知的顶层字段视为校验失败，不收进 `attributes`。少字段、类型不对、分数或国家代码越界，整份结果拒绝，不把部分字段写入 `ok` 行。第一阶段的提示词不要求模型输出 `attributes`。

这组字段不包含标题原文、链接和发布时间。那三项只来自 RSS 和页面元数据。

## 看板没有接口

`var/board-data.json` 是当次从 SQLite 导出的快照，`var/board.html` 内嵌同一份。筛选在浏览器内完成，不请求本机或远程接口。因此这份 HTML 被拷走后仍然可以筛选和打开原文链接。JSON 不回写数据库。
