# 数据库说明

日期：2026-11-09

库文件的默认路径是 `config.yaml` 的 `paths.database`。本文只说明表结构。引擎是 SQLite。本文是表、字段和约束的唯一说明。链路见 `design.md`。看板只读导出结果，不另存一份业务数据。

## 约定

- 时间存 UTC，格式 `YYYY-MM-DDTHH:MM:SSZ`。页面上的北京时间由界面换算，不入库。配置里的 `Asia/Shanghai` 就是北京时间。
- 布尔值用整数，0 为否，1 为是。
- 主键为整数时由数据库自增。源的主键用稳定的文本 id。
- 当前结构版本写入 `schema_meta.version`，现在是第 3 版。第 1 版打开时给 `poll_runs` 补上 `task_id` 和 `trigger`，并建 `task_fires`。第 2 版打开时建 `tags` 和 `item_tags`，写入种子标签，不改已有解析，也不给旧新闻打标签。然后变成第 3 版。旧运行记录和新闻仍在。改字段时升高版本，并在本文留下变更，不静默改旧库。

## schema_meta

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| version | INTEGER | 主键 | 结构版本 |

## feeds

一条 RSS 源。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | TEXT | 主键 | 稳定 id，如 `ercc_echo_flash` |
| name | TEXT | 非空 | 看板上的来源名 |
| url | TEXT | 非空 | RSS 地址 |
| enabled | INTEGER | 非空，默认 1 | 0 时轮询跳过 |

## items

一篇新闻。`canonical_url` 是去重键。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | INTEGER | 主键 | 内部 id |
| canonical_url | TEXT | 非空，唯一 | 规范链接 |
| source_url | TEXT | 非空 | RSS 给出的原始链接 |
| feed_id | TEXT | 非空，参照 feeds.id | 来源 |
| title | TEXT | 非空 | RSS 标题，模型不得覆盖 |
| summary | TEXT | 可空 | RSS 摘要 |
| published_at | TEXT | 可空 | 发布时间，UTC。无法解析则为空 |
| body_status | TEXT | 非空 | `ok` 正文已提取；`partial` 正文失败，已改用摘要；`missing` 尚未抓取 |
| body_text | TEXT | 可空 | 提取出的正文。失败时为空 |
| first_seen_at | TEXT | 非空 | 首次入库时间 |
| updated_at | TEXT | 非空 | 条目最后更新时间 |

索引：`(feed_id, published_at)`。

规范链接的算法：

1. 解析绝对 URL。相对链接先按该条 RSS 的源地址补全。
2. 主机名改为小写，去掉片段。
3. 去掉这些查询参数：`utm_source`、`utm_medium`、`utm_campaign`、`utm_term`、`utm_content`、`fbclid`、`gclid`。其余查询保留。
4. 默认端口不写入。路径为空时写成 `/`。

## analyses

一篇条目当前的解析结果。每个 `item_id` 至多一行。成功之后，只要 RSS 标题和规范链接没变，就不再覆盖。状态为 `failed` 或 `unconfigured` 时，下次轮询可以更新这一行。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| item_id | INTEGER | 主键，参照 items.id | 对应条目 |
| status | TEXT | 非空 | `ok`、`failed`、`unconfigured` |
| country_code | TEXT | 可空 | 两位国家代码或 `UN`。仅 `ok` 时必填 |
| title_zh | TEXT | 可空 | 中文标题。仅 `ok` 时必填 |
| summary_zh | TEXT | 可空 | 中文要点速览。仅 `ok` 时必填 |
| score | INTEGER | 可空 | 1 到 5。仅 `ok` 时必填 |
| reason | TEXT | 可空 | 简短中文理由 |
| storage_positive | INTEGER | 可空 | 旧解析留下的布尔标记。新的成功结果不再写入。看板上的名称仍来自 `board.flag` |
| attributes | TEXT | 非空，默认 `{}` | 一层 JSON 对象。新闻类型、省、市、区等扩展字段写在这里。事件标签不写在这里，见 `item_tags` |
| model | TEXT | 可空 | 实际返回结果的模型 id |
| error | TEXT | 可空 | 失败原因。`ok` 时为空 |
| analyzed_at | TEXT | 非空 | 最近一次尝试的时间 |

`ok` 行若缺上表标明的必填字段，视为写入前校验失败，改记为 `failed`。

## poll_runs

一次轮询。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | INTEGER | 主键 | 运行 id |
| started_at | TEXT | 非空 | 开始时间 |
| finished_at | TEXT | 可空 | 结束时间。中断时为空 |
| status | TEXT | 非空 | `running`、`ok`、`partial`、`failed` |
| task_id | TEXT | 非空，默认 `''` | 按计划立刻跑时写下该计划的 id。页头立即抓取和命令行 `poll` 为空。第 1 版升级来的行也为空 |
| trigger | TEXT | 非空，默认 `''` | 触发方式。定时是 `schedule`，立刻跑是 `manual`。第 1 版留下的记录为空 |

`task_id` 和 `trigger` 都是 `TEXT NOT NULL DEFAULT ''`。`ok` 表示启用的源都抓取成功，且看板已写出。`partial` 表示至少一个源失败，但看板已写出。`failed` 表示数据库或看板没有写完。

## task_fires

某一档定时是否已经跑过。手动立刻跑不占这一档。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| task_id | TEXT | 主键之一，非空 | 计划 |
| slot | TEXT | 主键之一，非空 | 这一档 |
| started_at | TEXT | 非空 | 开始时间 |
| status | TEXT | 非空 | 这一档的结果 |
| error | TEXT | 非空，默认 `''` | 失败原因 |

主键是 `(task_id, slot)`。第 1 版的库打开时补上 `poll_runs` 的两列并建立这张表，版本改为 2。已经记下的运行记录还在。

## poll_run_feeds

某次运行里单个源的结果。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| run_id | INTEGER | 主键之一，参照 poll_runs.id | 运行 |
| feed_id | TEXT | 主键之一，参照 feeds.id | 源 |
| status | TEXT | 非空 | `ok` 或 `failed` |
| error | TEXT | 可空 | 失败原因 |
| item_count | INTEGER | 非空，默认 0 | 本次从该源读到的条目数 |

## 不保存的内容

密钥、完整提示词、网页原始 HTML 和 RSS 原文不入库。日志文件也不写入这个库。国家中文名、大洲和坐标也不入库，展示时由对照数据换算。

## tags

一条事件标签。种子是极端天气、战争、地缘政治、停电。编号稳定。打开已有库时用 `INSERT OR IGNORE`，不覆盖已经存在的行。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | TEXT | 主键 | 稳定编号，如 `outage` |
| name | TEXT | 非空 | 看板上的名称 |
| definition | TEXT | 非空 | 给模型和人看的边界说明 |
| status | TEXT | 非空 | `active` 或 `retired`。停用的编号不再接受新的解析 |
| vocab_version | INTEGER | 非空 | 这条标签所属的词表版本。当前种子是 1 |

## item_tags

一条新闻打中的标签。只在新的成功解析里写入。升级不给旧新闻补行。已经成功的解析被跳过，因此日常轮询也不会改这些行。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| item_id | INTEGER | 主键之一，参照 items.id | 新闻 |
| tag_id | TEXT | 主键之一，参照 tags.id | 标签编号 |
| vocab_version | INTEGER | 非空 | 打标时的词表版本 |

`attributes` 仍是一层扩展字段，不是这套标签库。关注组和钉钉发送记录都不在这一版。
