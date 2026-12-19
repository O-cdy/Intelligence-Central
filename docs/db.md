# 数据库说明

日期：2026-12-02

库文件的默认路径是 `config.yaml` 的 `paths.database`。本文只说明表结构。引擎是 SQLite。本文是表、字段和约束的唯一说明。链路见 `design.md`。看板只读导出结果，不另存一份业务数据。

## 约定

- 时间存 UTC，格式 `YYYY-MM-DDTHH:MM:SSZ`。页面上的北京时间由界面换算，不入库。配置里的 `Asia/Shanghai` 就是北京时间。
- 布尔值用整数，0 为否，1 为是。
- 主键为整数时由数据库自增。源的主键用稳定的文本 id。
- 当前结构版本写入 `schema_meta.version`，现在是第 22 版。第 17 版给 `items` 加上 `body_via`，给 `feeds` 加上 `kind` 和 `open_page`。不回填旧稿正文，也不改已有分数。第 1 版打开时给 `poll_runs` 补上 `task_id` 和 `trigger`，并建 `task_fires`。第 2 版打开时建 `tags` 和 `item_tags`，写入种子标签，不改已有解析。第 4 版打开时建 `indicators`、`goals`、`goal_readings`、`goal_reading_tags`。第一次写入地方指标和四个主题，并建立「默认任务」。已经成功的解析复制到这条任务下，不调用模型，也不改原来的译文、分数和标签。第 5 版打开时，用 RSS 标题对名录重写每条 `country_code`：唯一命中写成该代码，否则写成 `UN`。不调用模型，不改译文、分数和标签。第 6 版给任务加上 `read_with_model`，已有任务写成关闭；给主题加上命中词，空着的才写入 `data/topic-terms.json`；给解读加上 `tag_source`。已经成功的解读标成 `model`，不改译文、分数和标签。还没有成功解析的稿子按标题写一条 `rule` 阅读。然后写成第 6 版。第 7 版给共用解析和任务解读加上可空的 `title_en`、`summary_en`。已经成功的解读不重算，缺英文的稿子留空，等以后的新稿在任务打开模型时再写。不改已有译文、分数、标签和模型开关。然后写成第 7 版。第 8 版给 `items` 加上可空的 `source_updated_at`。已有的 `published_at` 保持原值，不从标题、链接或首次入库时间回填。来源没给更新时间的行留空，等下一次轮询再写。然后写成第 8 版。第 9 版给 `analyses` 加上 `body_zh`，并建立 `outlet_sends`。已有译文、分数和标签不改，全文中文留空。当时打算等达到 3 分再写；现行轮询不写这一列。然后写成第 9 版。第 10 版按 `data/ai-topics.json` 写入 AI 三级主题，并停用原来的「模型」。AI 任务的主题范围改成这棵树的根。已有 AI 阅读按标题重打标签，命中下级时带上上级；不调用模型，不改译文和分数。然后写成第 10 版。第 11 版给任务加上英文名称 `name_en`。中文名仍是 `name`。英文名为空、且中文名是「默认任务」「AI 行业新闻」或「储能」时，写入一份人工英文名；其它任务留空。已经填写的英文名不覆盖。不调用模型，不改译文、分数和标签。然后写成第 11 版。第 12 版给 `analyses` 加上 `brief_grade`。空串表示没有导语或要点，`lede` 是译过的来源导语，`body` 是用正文写成的要点。已有译文不改写，不调用模型，不改分数和标签。然后写成第 12 版。第 13 版把 `goal_readings.score` 和 `analyses.score` 里 1 到 5 的分数乘以 20，已经大于 5 的不乘，空分不动。同时用 `data/ai-goal.json` 和 `data/pilot-goal.json` 覆盖 AI 与储能的评分提示词。不调用模型，不改译文和主题。第 14 版把 `goal_reading_tags` 改名为 `goal_reading_topics`，`tag_id` 改名为 `topic_id`，`tag_source` 改名为 `topic_source`。`item_tags` 里若有指标表找不到的编号，升级中止，旧表保留。对得上的关联补进阅读。然后删除 `tags` 和 `item_tags`。AI 主题的显示名按 `data/ai-topics.json` 写一次。任务加上 `qualify_terms`。停用的光储任务和它的 11 个主题在这一次写入。然后写成第 14 版。第 15 版给 `poll_run_feeds` 加上 `error_class`，给 `poll_runs` 加上无日期条数和预算中止条数，并建立 `poll_run_accounts`。给 `analyses` 和 `goal_readings` 加上可空的 `prompt_hash` 与 `model_spec_hash`。已有行写成空串，不重跑模型，不改译文、分数、主题和规范链接。然后写成第 15 版。旧运行记录和新闻仍在。改字段时升高版本，并在本文留下变更，不静默改旧库。第 16 版给任务加上 `wants_brief`，已有任务写成当时的 `read_with_model`；给 `items` 加上 `text_cohort`，已有行保持 0，只有新插入写成 1；给 `analyses` 加上 `text_state`，已有行留空。不补译旧稿，不重算已有分数。然后写成第 16 版。

第 18 版补 `items` 的作者、分类、guid、语言、RSS 源、评论 URL 和图片状态。第 19 版补 `publisher_url` 与 `publisher_state`。第 20 版补 `title_via`、`summary_via`、`link_via`、`published_via`、`updated_via`。第 21 版补 `goal_readings.score_basis`。第 22 版只给 `goal_readings` 加上 `score_struct`，默认 `{}`。不改已有分数、理由、主题和 `score_basis`。旧行读到 `{}` 时，相关性当未知，筛选不得当成相关。

## schema_meta

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| version | INTEGER | 主键 | 结构版本 |

## feeds

一条新闻源。`kind` 区分类型。出厂行都是 `rss`。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| id | TEXT | 主键 | 稳定 id，如 `ercc_echo_flash` |
| name | TEXT | 非空 | 看板上的来源名 |
| url | TEXT | 非空 | RSS 地址 |
| enabled | INTEGER | 非空，默认 1 | 0 时轮询跳过 |
| kind | TEXT | 非空，默认 `rss` | `rss`、`html_list`、`json_list`、`push`、`browser_list`。第 17 版加上。已有行写成 `rss` |
| open_page | INTEGER | 非空，默认 0 | 1 时，评分前为还没有合格正文的新稿打开原文页。出厂打开 Hugging Face、DeepMind、Mistral，以及储能冒烟的能源危机、管道与咽喉、核电 |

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
| body_status | TEXT | 非空 | `ok` 正文已提取。`missing` 尚未抓取。`request_failed` 请求失败，下一轮可再试。`blocked` 被拦截或付费墙。`short` 不足 `extract.min_chars`，或谷歌新闻链接确认没有站外地址、因此没有把壳页当正文。`menu` 像菜单，或整页是校验，或抽出的层只是其他稿的标题和导语。`partial` 是旧的空失败，不再新写 |
| body_text | TEXT | 可空 | 提取出的正文。失败时为空 |
| body_via | TEXT | 非空，默认空串 | 第 17 版加上。成功时记下 `feed`、`itemprop`、`article`、`main`、`jsonld`、`readability` 或 `push`。失败为空 |
| first_seen_at | TEXT | 非空 | 首次入库时间。不是来源的发布时间 |
| updated_at | TEXT | 非空 | 我们写入这一行的时间。不是来源的更新时间 |
| text_cohort | INTEGER | 非空，默认 0 | 第 16 版加上。只有当时新插入的行写成 1。已有规范链接再次出现不改。0 的稿不再补标题或要点 |

索引：`(feed_id, published_at)`。

规范链接的算法：

1. 解析绝对 URL。相对链接先按该条 RSS 的源地址补全。
2. 主机名改为小写，去掉片段。
3. 去掉这些查询参数：`utm_source`、`utm_medium`、`utm_campaign`、`utm_term`、`utm_content`、`fbclid`、`gclid`。其余查询保留。
4. 默认端口不写入。路径为空时写成 `/`。

本轮不增加去掉的查询参数，也不改唯一约束。若以后要加强清洗，必须先改本文、升高结构版本，并写出旧键到新键的迁移：重新计算已有 `canonical_url`，冲突的行合并到已有条目，不得静默换键。在迁移完成之前，入库和去重仍用这一节的四步算法。

## analyses

一篇新闻共用的地点和译文。每个 `item_id` 至多一行。标题或要点写成之后不再覆盖。这一版不把导语升级成正文。不按目标任务各存一份。分数和标签不写在这里。`score` 和 `reason` 是旧的整包解读留下的，阅读页不再读它们。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| item_id | INTEGER | 主键，参照 items.id | 对应条目 |
| status | TEXT | 非空 | `ok`、`failed`、`unconfigured` |
| country_code | TEXT | 可空 | 两位国家代码、`EU` 或 `UN`。只来自标题名录的唯一命中，确定不了是 `UN`。模型不写这一列。一篇新闻只存一份 |
| title_zh | TEXT | 可空 | 中文标题。仅 `ok` 时必填 |
| title_en | TEXT | 可空 | 英文标题。新的成功结果必填。旧的成功结果可以留空 |
| summary_zh | TEXT | 可空 | 中文导语或要点。只翻译标题时留空 |
| summary_en | TEXT | 可空 | 英文导语或要点。只翻译标题时留空。旧的成功结果可以留空 |
| brief_grade | TEXT | 非空，默认空串 | `lede` 是来源导语的译文，`body` 是正文写成的要点。空串表示没有这段文字 |
| body_zh | TEXT | 非空，默认空串 | 共用的全文中文。已有内容保留。当前轮询不再写入。不放分数 |
| score | INTEGER | 可空 | 旧解读留下的分数。新的译文不再写入。任务分数见 `goal_readings` |
| reason | TEXT | 可空 | 旧解读留下的理由。新的译文不再写入 |
| storage_positive | INTEGER | 可空 | 旧解析留下的布尔标记。新的成功结果不再写入。看板上的名称仍来自 `board.flag` |
| attributes | TEXT | 非空，默认 `{}` | 一层 JSON 对象。新闻类型、省、市、区等扩展字段写在这里。事件标签不写在这里，见 `item_tags` |
| model | TEXT | 可空 | 实际返回结果的模型 id |
| error | TEXT | 可空 | 失败原因。`ok` 时为空 |
| analyzed_at | TEXT | 非空 | 最近一次尝试的时间 |
| prompt_hash | TEXT | 非空，默认 `''` | 这一次实际送出的提示词正文的 SHA-256，十六进制小写。日志和接口不写提示词正文。旧行为空，不回填 |
| model_spec_hash | TEXT | 非空，默认 `''` | 模型编号、订阅标识、超时、max_tokens、temperature 的规格哈希，算法在 `design.md` 的「NewAPI 的边界」里固定。旧行为空，不回填 |
| text_state | TEXT | 非空，默认空串 | 空串表示共用文字还没完成。`ok` 表示要点已经能用。`title` 表示只译了标题，要点留空，这不是模型失败。`failed` 表示这次请求失败，下一轮还可再试。`stopped` 只表示模型已经返回、标题仍不能用，或这次应当写要点却是空的。没有密钥、预算中止和暂停不写 `stopped`。失败原因写在 `error` |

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
| undated_count | INTEGER | 非空，默认 0 | 这一轮见到、且没有发布时间的条目数。第 15 版加上。不是源失败 |
| budget_stopped | INTEGER | 非空，默认 0 | 因达到 `poll.max_model_calls_per_run` 而跳过的模型次数。第 15 版加上。0 表示没有熔断或未设总帽 |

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
| error_class | TEXT | 非空，默认 `''` | 第 15 版加上。旧行留空。取值见下 |

`error_class` 与 `status` 一起读，不替换 `status`：

| error_class | 何时 | status |
|---|---|---|
| `ok` | 拉到至少一条 | `ok` |
| `empty` | 源打开成功，但这一轮一条都没有 | `ok` |
| `timeout` | 请求超时 | `failed` |
| `http` | 状态码失败、超字节上限、协议拒绝 | `failed` |
| `parse` | 字节取回后无法解析，或订阅带 DTD / 实体声明被拒绝 | `failed` |
| `other` | 其余失败 | `failed` |
| `''` | 第 15 版之前的行 | 保持原值 |

控制台「失败的源」只统计 `status` 为 `failed` 的行。空源单独展示，不进失败名单。只读旧行时，空的 `error_class` 不当作 `ok`，也不当作一种新的失败。

## poll_run_accounts

一次运行里按桶记账。第 15 版建立。用来把空源、超时、无日期和预算中止分开，不把它们写成同一种失败。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| run_id | INTEGER | 主键之一，参照 poll_runs.id | 运行 |
| bucket | TEXT | 主键之一 | 桶名 |
| count | INTEGER | 非空，默认 0 | 这一桶的条数 |

桶名是稳定英文：`feed_ok`、`feed_empty`、`feed_timeout`、`feed_http`、`feed_parse`、`feed_other`、`items_undated`、`model_ok`、`model_failed`、`model_unconfigured`、`model_budget`、`translate_ok`、`translate_failed`、`text_with_brief`。`translate_ok` 是成功的共用文字次数。`text_with_brief` 是其中这次带了要点的次数。`model_ok` 仍是评分成功次数。以后加桶只追加名称，不改已有行。没有发生的桶可以不写行，读出时当作 0。

## 不保存的内容

密钥、网页原始 HTML 和 RSS 原文不入库。日志文件也不写入这个库。目标任务的评分提示词存在 `goals`。翻译和要点字段仍在表里，轮询不读。地方的中文名、大洲和坐标存在 `indicators`，出厂文件只在第一次写入时种入。

`tags` 和 `item_tags` 在第 14 版删除。四个事件主题在 `indicators` 里，阅读上的主题在 `goal_reading_topics`。`attributes` 仍是一层扩展字段。标题和要点见 `analyses`。主题和分数见当前目标任务的 `goal_readings`。

## indicators

一条指标。两套词表分开存：`place` 是地方，`topic` 是主题。编号稳定。第一次打开时，把 `data/countries.json` 写成地方，并补上 `EU` / 欧盟。四个事件标签写成主题，上级先空着。已有行用 `INSERT OR IGNORE`，出厂文件不再覆盖。第 10 版另写 AI 三级主题，这一次会覆盖这些 AI 编号的名称、上级和命中词；之后打开不再覆盖。`UN` 不是指标，仍表示未知地点。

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
| name | TEXT | 非空，可为空串 | 中文名称。留空时阅读页的中文界面用 `name_en`。升级写入的是「默认任务」 |
| name_en | TEXT | 非空，可为空串 | 英文名称。阅读页的英文界面用它。留空时用 `name`。不由模型翻译 |
| enabled | INTEGER | 非空，默认 1 | 0 时不参与这一轮的源并集，也不做解读 |
| feed_ids | TEXT | 非空 | JSON 数组。空数组是「全部」，含以后新增的启用源 |
| place_ids | TEXT | 非空 | JSON 数组。空数组是「全球」。否则地点必须落在所选指标或其下级 |
| topic_ids | TEXT | 非空 | JSON 数组。空数组是「全部」。模型仍只能交在用主题 |
| translate_model | TEXT | 非空，可为空串 | 留下的列。轮询不读，控制台不再编辑。保存任务时原样写回 |
| translate_prompt | TEXT | 非空，可为空串 | 同上 |
| brief_model | TEXT | 非空，可为空串 | 同上 |
| brief_prompt | TEXT | 非空，可为空串 | 同上 |
| score_model | TEXT | 非空，可为空串 | 评分模型。一个编号，或按顺序排列的 JSON 数组。空着则沿用订阅顺序 |
| score_prompt | TEXT | 非空，可为空串 | 评分提示词。分值是 1 到 100，尺度写在这段提示词里 |
| read_with_model | INTEGER | 非空，默认 0 | 1 时这个任务才评分。不决定要不要写共用标题。列名保留 |
| wants_brief | INTEGER | 非空，默认 0 | 1 时，地区罩住的新稿在共用文字里写要点。第 16 版把已有任务写成当时的 `read_with_model`。更新请求没带这个字段时不改已有值 |
| qualify_terms | TEXT | 非空，默认 `[]` | 入库词的 JSON 数组。空数组表示不设门。光储用它挡住未命中的新稿 |

`default` 不能删除。登记顺序仍是先评分，再写共用文字。评分只占每个源每轮有限的几篇，写进 `goal_readings`。共用文字不占这几篇：只给第 16 版之后新插入的稿发一次请求，写进 `analyses`。有启用任务需要要点且地区罩住时，手头已有的导语写成 `lede`，已有的正文写成 `body`；否则只写标题，要点留空。这一版不把导语换成正文，也不为补要点打开网页。评分前的 `fetch_body` 只给 `open_page` 打开的源补正文，不占评分名额。没有正文也没有合格导语的新稿不评分。不再请求全文。已有 `body_zh` 保留。任务指定了评分模型时，当前这个失败就换下一个。

## outlet_sends

已经从这个出口送出的条目。每个 `(goal_id, item_id)` 至多一行。只记录发送成功的时刻，不另存一份稿。

## goal_readings

一篇新闻在一个目标任务下的分数、理由和主题。每个 `(goal_id, item_id)` 至多一行。这一行已经是 `ok` 时不再覆盖。标题和要点在 `analyses`，不从这一行再抄给别的任务。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| goal_id | TEXT | 主键之一，参照 goals.id | 目标任务 |
| item_id | INTEGER | 主键之一，参照 items.id | 新闻 |
| status | TEXT | 非空 | `ok`、`rule`、`failed`、`unconfigured`、`thin`、`held`。`rule` 是命中词写的底，没有译文和分数。`thin` 是材料不足或被储能软新闻挡住，没有分数，也不算评分失败。`held` 是待补：没有正文也没有合格导语，但标题本身明确相关，不打分，也不占每源 3 个评分名额。`error` 为 `title` |
| title_zh | TEXT | 可空 | 旧解读留下的中文标题。新的分数行可以留空，阅读用 `analyses` |
| title_en | TEXT | 可空 | 旧解读留下的英文标题。新的分数行可以留空 |
| summary_zh | TEXT | 可空 | 旧解读留下的要点。新的分数行可以留空 |
| summary_en | TEXT | 可空 | 旧解读留下的英文要点。新的分数行可以留空 |
| score | INTEGER | 可空 | 1 到 100。空着表示还没打分。第 13 版把原来的 1 到 5 乘了 20 |
| reason | TEXT | 可空 | 简短理由 |
| model | TEXT | 非空，可为空串 | 实际用过的模型。分段时用逗号接起来 |
| error | TEXT | 非空，可为空串 | 失败原因 |
| analyzed_at | TEXT | 非空 | 写入时间 |
| topic_source | TEXT | 非空，可为空串 | `rule` 或 `model`。成功的模型阅读是 `model` |
| prompt_hash | TEXT | 非空，默认 `''` | 这一次实际送出的提示词正文的 SHA-256，十六进制小写。日志和接口不写提示词正文。旧行为空，不回填 |
| model_spec_hash | TEXT | 非空，默认 `''` | 模型编号、订阅标识、超时、max_tokens、temperature 的规格哈希，算法在 `design.md` 的「NewAPI 的边界」里固定。旧行为空，不回填 |
| score_basis | TEXT | 非空，默认 `''` | 灾害任务的依据：`happened`、`threat`、`none`，或空串。第 21 版加入。威胁只压这条任务的分数，不读 `reason` |
| score_struct | TEXT | 非空，默认 `'{}'` | 第 22 版。这一次评分的结构化字段，JSON，`schema` 固定为 1。键是 `relevance`、`item_kind`、`evidence_ok`、`basis`。旧行为 `{}`，不回填 |

`goal_readings` 的评分提示词哈希按该任务这一次用到的正文计算。任务附录接在共用评分包之后；附录为空时用 `prompts/score/appendix-<任务>.md`。哈希算实际送出的全文。`analyses` 按翻译或要点这一次实际拼接并送出的正文计算。分段多次调用时，哈希按各次结果用逗号连接，顺序与 `model` 字段一致。计算规则见 `design.md`。

## goal_reading_topics

这个目标任务给这篇新闻打上的主题。地点不写在这里。第 14 版由 `goal_reading_tags` 改名而来。

| 列 | 类型 | 约束 | 含义 |
|---|---|---|---|
| goal_id | TEXT | 主键之一，参照 goal_readings | 目标任务 |
| item_id | INTEGER | 主键之一，参照 goal_readings | 新闻 |
| topic_id | TEXT | 主键之一，参照 indicators.id | 主题编号 |

战争和地缘政治可以同时出现。钉钉发送记录仍不在这一版。

## 归并表（预留，本轮不创建）

下面不上线。审查用，落地前须先改 `prd.md` 再改本节并升版本。本轮不创建这些表，也不在 `items` 或 `goal_readings` 上预加 `group_id`。

预留草案（不要写入当前库）：

```text
event_groups
  id              TEXT 主键
  goal_id         TEXT 参照 goals.id，可空表示跨任务预留；第一期若做，按目标任务分开放组
  title_zh        TEXT 可空，展示用，可后写
  title_en        TEXT 可空
  created_at      TEXT 非空
  updated_at      TEXT 非空

event_group_items
  group_id        TEXT 主键之一，参照 event_groups.id
  item_id         INTEGER 主键之一，参照 items.id
  goal_id         TEXT 主键之一，参照 goals.id
  added_at        TEXT 非空
```

约束草案：同一 `(goal_id, item_id)` 至多进入一个组。组不是第二条新闻。打开组仍定位到原来的 `items` 行。删除组只删关联，不删新闻。

事件编号将来独立于 `items.id`。`items.id` 没有 `AUTOINCREMENT`，删行后可能复用，不能当稳定公开编号。`canonical_url` 才是新闻去重键。将来的事件表要另有 `public_id`，合并后旧编号用 `merged_into` 指向保留事件，并用 `status` 表示是否还在。这些列现在不建。

只登记名字、本轮不建表：`story_digests` 保存一条事件的可读摘要；`story_links` 保存事件之间的关系；`facts` 与 `fact_articles` 保存可核对事实和它来自哪几篇新闻。

热点排在事件之后，读关联、源和时间，不替换 1 到 100 的分数，输出带 `rule_version` 的快照。没有事件层时不写新闻级热度。

日报只读已经写好的标题和要点，按 `Asia/Shanghai` 分日，存储仍用 UTC，快照自带提示词哈希，不反向改新闻。

读者收藏不入库。将来的浏览器键用前缀 `news-reader-state-v1`，避开 `platform-theme`、`news-board-theme`、`platform-locale`、`news-board-ui-lang`、`news-board-changelog-seen`、`news-board-read-v1`、`news-board-cards-v2`、`news-board-cards-timeline-v1`。记录版本 1 的形状是 `{version, items:[{type, canonical_url, item_id, saved_at, snapshot}]}`。导入按 `canonical_url` 合并，后来的 `saved_at` 获胜。`type` 先只允许 `item`，以后可以加 `event`。`item_id` 只是提示，对不上 `canonical_url` 时不得打开另一篇。

三类身份：读者状态在阅读页；产品运营者在新闻控制台；平台管理者在底座 `admin/` 与 `auth/`。本轮不接通登录。

将来若要让事件影响导出，再把 `merge` 和 `heat` 挪到 `render` 之前。那是单独一次顺序变更。登记顺序现在不变。文档中的目标顺序是：`ingest → rule_tags → fetch_body → score → translate → open_lede → merge → heat → render → outlet → report`。`heat` 和 `report` 本轮不登记。
