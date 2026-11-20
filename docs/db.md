# 数据库说明

日期：2026-11-18

库文件的默认路径是 `config.yaml` 的 `paths.database`。本文只说明表结构。引擎是 SQLite。本文是表、字段和约束的唯一说明。链路见 `design.md`。看板只读导出结果，不另存一份业务数据。

## 约定

- 时间存 UTC，格式 `YYYY-MM-DDTHH:MM:SSZ`。页面上的北京时间由界面换算，不入库。配置里的 `Asia/Shanghai` 就是北京时间。
- 布尔值用整数，0 为否，1 为是。
- 主键为整数时由数据库自增。源的主键用稳定的文本 id。
- 当前结构版本写入 `schema_meta.version`，现在是第 8 版。第 1 版打开时给 `poll_runs` 补上 `task_id` 和 `trigger`，并建 `task_fires`。第 2 版打开时建 `tags` 和 `item_tags`，写入种子标签，不改已有解析。第 4 版打开时建 `indicators`、`goals`、`goal_readings`、`goal_reading_tags`。第一次写入地方指标和四个主题，并建立「默认任务」。已经成功的解析复制到这条任务下，不调用模型，也不改原来的译文、分数和标签。第 5 版打开时，用 RSS 标题对名录重写每条 `country_code`：唯一命中写成该代码，否则写成 `UN`。不调用模型，不改译文、分数和标签。第 6 版给任务加上 `read_with_model`，已有任务写成关闭；给主题加上命中词，空着的才写入 `data/topic-terms.json`；给解读加上 `tag_source`。已经成功的解读标成 `model`，不改译文、分数和标签。还没有成功解析的稿子按标题写一条 `rule` 阅读。然后写成第 6 版。第 7 版给共用解析和任务解读加上可空的 `title_en`、`summary_en`。已经成功的解读不重算，缺英文的稿子留空，等以后的新稿在任务打开模型时再写。不改已有译文、分数、标签和模型开关。然后写成第 7 版。第 8 版给 `items` 加上可空的 `source_updated_at`。已有的 `published_at` 保持原值，不从标题、链接或首次入库时间回填。来源没给更新时间的行留空，等下一次轮询再写。然后写成第 8 版。旧运行记录和新闻仍在。改字段时升高版本，并在本文留下变更，不静默改旧库。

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
| published_at | TEXT | 可空 | 首次记到的发布时间，UTC。RSS 的 `pubDate` 或 Atom 的 `published`。后来的轮询不再改它。来源没给就空着，不用更新时间去填 |
| source_updated_at | TEXT | 可空 | 来源给出的最后更新时间，UTC。Atom 的 `updated`，或 RSS 条目上的 `updated` / `modified`。有新值才改。没有就空 |
| body_status | TEXT | 非空 | `ok` 正文已提取；`partial` 正文失败，已改用摘要；`missing` 尚未抓取 |
| body_text | TEXT | 可空 | 提取出的正文。失败时为空 |
| first_seen_at | TEXT | 非空 | 首次入库时间。不是来源的发布时间 |
| updated_at | TEXT | 非空 | 我们写入这一行的时间。不是来源的更新时间 |

索引：`(feed_id, published_at)`。

规范链接的算法：

1. 解析绝对 URL。相对链接先按该条 RSS 的源地址补全。
2. 主机名改为小写，去掉片段。
3. 去掉这些查询参数：`utm_source`、`utm_medium`、`utm_campaign`、`utm_term`、`utm_content`、`fbclid`、`gclid`。其余查询保留。
4. 默认端口不写入。路径为空时写成 `/`。

## analyses

一篇新闻共用的地点和译文。每个 `item_id` 至多一行。标题和要点成功之后不再覆盖，也不按目标任务各存一份。分数和标签不写在这里。`score` 和 `reason` 是旧的整包解读留下的，阅读页不再读它们。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| item_id | INTEGER | 主键，参照 items.id | 对应条目 |
| status | TEXT | 非空 | `ok`、`failed`、`unconfigured` |
| country_code | TEXT | 可空 | 两位国家代码、`EU` 或 `UN`。只来自标题名录的唯一命中，确定不了是 `UN`。模型不写这一列。一篇新闻只存一份 |
| title_zh | TEXT | 可空 | 中文标题。仅 `ok` 时必填 |
| title_en | TEXT | 可空 | 英文标题。新的成功结果必填。旧的成功结果可以留空 |
| summary_zh | TEXT | 可空 | 中文要点速览。仅 `ok` 时必填 |
| summary_en | TEXT | 可空 | 英文要点。新的成功结果必填。旧的成功结果可以留空 |
| score | INTEGER | 可空 | 旧解读留下的分数。新的译文不再写入。任务分数见 `goal_readings` |
| reason | TEXT | 可空 | 旧解读留下的理由。新的译文不再写入 |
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

密钥、网页原始 HTML 和 RSS 原文不入库。日志文件也不写入这个库。目标任务的评分提示词存在 `goals`。翻译和要点字段仍在表里，轮询不读。地方的中文名、大洲和坐标存在 `indicators`，出厂文件只在第一次写入时种入。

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

`attributes` 仍是一层扩展字段，不是这套标签库。`tags` 和 `item_tags` 是旧的共用打标留下的，阅读页不再读它们。标题和要点见 `analyses`。标签和分数见当前目标任务的 `goal_readings`。

## indicators

一条标签指标。两套词表分开存：`place` 是地方，`topic` 是主题。编号稳定。第一次打开时，把 `data/countries.json` 写成地方，并补上 `EU` / 欧盟。四个事件标签写成主题，上级先空着。已有行用 `INSERT OR IGNORE`，出厂文件不再覆盖。`UN` 不是指标，仍表示未知地点。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | TEXT | 主键 | 稳定编号。地方用国家代码或 `EU`，主题用 `war` 这类编号 |
| vocabulary | TEXT | 非空 | `place` 或 `topic` |
| name | TEXT | 非空 | 看板上的名称。`EU` 是欧盟 |
| definition | TEXT | 非空，可为空串 | 边界说明。停用前仍交给模型的是在用主题 |
| parent_id | TEXT | 可空，参照 indicators.id | 上级。必须属于同一套。地方的上层是市场，下层是国家或欧盟这类地区 |
| status | TEXT | 非空 | `active` 或 `retired`。停用的编号不再交给模型 |
| kind | TEXT | 非空，可为空串 | 地方可标 `country`、`region`、`market` |
| continent | TEXT | 非空，可为空串 | 大洲。阅读页优先用这里的名称和坐标 |
| lat | REAL | 可空 | 纬度 |
| lon | REAL | 可空 | 经度 |
| terms | TEXT | 非空，默认 `[]` | 主题命中词的 JSON 数组。地方留空数组。只匹配 RSS 标题 |

有下级、已经被解读使用，或已有新闻把这个编号当作地点时，不能删除，只能停用。

## goals

一条目标任务。采集不按任务各抓一次；源的范围记在这里，轮询取启用任务的并集。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | TEXT | 主键 | 稳定编号。升级写入的是 `default` |
| name | TEXT | 非空 | 名称。升级写入的是「默认任务」 |
| enabled | INTEGER | 非空，默认 1 | 0 时不参与这一轮的源并集，也不做解读 |
| feed_ids | TEXT | 非空 | JSON 数组。空数组是「全部」，含以后新增的启用源 |
| place_ids | TEXT | 非空 | JSON 数组。空数组是「全球」。否则地点必须落在所选指标或其下级 |
| topic_ids | TEXT | 非空 | JSON 数组。空数组是「全部」。模型仍只能交在用主题 |
| translate_model | TEXT | 非空，可为空串 | 留下的列。轮询不读，控制台不再编辑。保存任务时原样写回 |
| translate_prompt | TEXT | 非空，可为空串 | 同上 |
| brief_model | TEXT | 非空，可为空串 | 同上 |
| brief_prompt | TEXT | 非空，可为空串 | 同上 |
| score_model | TEXT | 非空，可为空串 | 评分模型。一个编号，或按顺序排列的 JSON 数组。空着则沿用订阅顺序 |
| score_prompt | TEXT | 非空，可为空串 | 评分提示词。分值仍是 1 到 5，尺度写在这段提示词里 |
| read_with_model | INTEGER | 非空，默认 0 | 1 时才用模型阅读之后的新稿。已有任务升级时写成 0 |

`default` 不能删除。译文和要点按出厂提示词一条新闻只请求一次，写进 `analyses`。评分按这个任务自己的提示词再请求一次，写进 `goal_readings`。任务指定了评分模型时，当前这个失败就换下一个。

## goal_readings

一篇新闻在一个目标任务下的分数、理由和标签。每个 `(goal_id, item_id)` 至多一行。这一行已经是 `ok` 时不再覆盖。标题和要点在 `analyses`，不从这一行再抄给别的任务。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| goal_id | TEXT | 主键之一，参照 goals.id | 目标任务 |
| item_id | INTEGER | 主键之一，参照 items.id | 新闻 |
| status | TEXT | 非空 | `ok`、`rule`、`failed`、`unconfigured`。`rule` 是命中词写的底，没有译文和分数 |
| title_zh | TEXT | 可空 | 旧解读留下的中文标题。新的分数行可以留空，阅读用 `analyses` |
| title_en | TEXT | 可空 | 旧解读留下的英文标题。新的分数行可以留空 |
| summary_zh | TEXT | 可空 | 旧解读留下的要点。新的分数行可以留空 |
| summary_en | TEXT | 可空 | 旧解读留下的英文要点。新的分数行可以留空 |
| score | INTEGER | 可空 | 1 到 5 |
| reason | TEXT | 可空 | 简短理由 |
| model | TEXT | 非空，可为空串 | 实际用过的模型。分段时用逗号接起来 |
| error | TEXT | 非空，可为空串 | 失败原因 |
| analyzed_at | TEXT | 非空 | 写入时间 |
| tag_source | TEXT | 非空，可为空串 | `rule` 或 `model`。成功的模型阅读是 `model` |

## goal_reading_tags

这个目标任务给这篇新闻打上的主题。地点不写在这里。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| goal_id | TEXT | 主键之一，参照 goal_readings | 目标任务 |
| item_id | INTEGER | 主键之一，参照 goal_readings | 新闻 |
| tag_id | TEXT | 主键之一，参照 indicators.id | 主题编号 |

战争和地缘政治可以同时出现。钉钉发送记录仍不在这一版。
