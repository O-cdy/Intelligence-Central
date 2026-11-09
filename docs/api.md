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
| 2 | 看板或数据库没有写完 |

没有其他子命令。不接受覆盖源地址、模型或密钥的命令行参数。密钥只来自环境变量。

调度每天 08:00（Asia/Shanghai）执行这一条命令。手动执行同一条命令。

## 环境

| 变量 | 默认 | 含义 |
|---|---|---|
| `NEWSBOARD_NEWAPI_BASE` | `https://agi-newapi.bluetti.com/v1` | 兼容 OpenAI 的接口根路径，不含末尾斜杠 |
| `NEWSBOARD_NEWAPI_API_KEY` | 空 | Bearer 密钥。为空时不发起模型请求 |

密钥为空时，新条目仍入库，对应 `analyses.status` 写 `unconfigured`，命令继续渲染看板。

## NewAPI

只使用聊天补全。

```text
POST {NEWSBOARD_NEWAPI_BASE}/chat/completions
Authorization: Bearer {NEWSBOARD_NEWAPI_API_KEY}
Content-Type: application/json
```

请求体：

| 字段 | 值 |
|---|---|
| model | 按顺序尝试，见下表 |
| temperature | 0 |
| max_tokens | 800 |
| messages | 一条 system，一条 user |

模型顺序：

| 顺序 | model |
|---|---|
| 1 | `Qwen/Qwen2.5-7B-Instruct` |
| 2 | `deepseek-ai/DeepSeek-V4-Flash` |
| 3 | `gpt-4o-mini` |

超时 60 秒。超时和 HTTP 429 对当前模型再试 1 次，然后换下一个。HTTP 400、401、403、404、503，以及响应表明模型不存在时，不重试，直接换下一个。三个模型都失败，则该条 `analyses.status` 为 `failed`。

system 消息要求只返回 JSON，字段与下一节相同。user 消息包含 RSS 标题，以及正文；正文不存在时改为 RSS 摘要。送入的正文最长约 6000 个字符，超出部分截断。提示词不写入日志和数据库。

响应只读取 `choices[0].message.content`。从中解析一个 JSON 对象。前后若有多余文字，先取出第一个完整对象；取不出或校验失败，按坏 JSON 处理。

## 模型 JSON

| 字段 | 类型 | 约束 |
|---|---|---|
| country_code | string | 两位大写字母，或 `UN` |
| title_zh | string | 非空 |
| summary_zh | string | 非空 |
| score | integer | 1 到 5 |
| reason | string | 可空 |
| storage_positive | boolean | 必填 |

多一个字段可以忽略。少字段、类型不对、分数或国家代码越界，整份结果拒绝，不把部分字段写入 `ok` 行。

这组字段不包含标题原文、链接和发布时间。那三项只来自 RSS 和页面元数据。

## 看板没有接口

`var/board.html` 在生成时带上当时的条目。筛选在浏览器内完成，不请求本机或远程接口。因此这份文件被拷走后仍然可以筛选和打开原文链接。
