# 评分包、材料门，以及四个未启用模块的契约

日期：2026-12-16

## 背景

任务口味原来散在 `prompts/score.md`、`prompts/translate.md`、`prompts/brief.md` 和库里的 `goals.score_prompt`。无正文又无合格导语时，用固定短语决定 `held` 或 `thin`。分数回执只有分数、理由和主题，否定句和专名没有单独字段。事件、热点、日报和读者收藏还没有输入输出契约。

2026-12-16 只读核对了业务库里启用的三个任务。`ai`、`disaster`、`pv` 的 `score_prompt` 与 `data/ai-goal.json`、`data/pilot-goal.json`、`data/pv-goal.json` 一致，因此附录按这三份出厂文案写入，不另造句子。

## 决定

提示词留在新闻产品的 `prompts/`。`prompt_pack.load` 展开 `{{变量}}` 和 `{{> 片段}}`。缺文件或变量就失败。`prompts/events/` 不参与这次加载。

非空的 `goals.score_prompt` 是附录，接在 `prompts/score/selection.md` 之后，不再整份替换。空附录用 `prompts/score/appendix-<任务>.md`。送出的系统文本就是展开结果。`prompt_hash` 仍是消息正文的 SHA-256，不另加列。

没有正文也没有合格导语时，一次短调用列出感兴趣且开着评分的任务，每个任务只接受 `PASS` 或 `UNKNOWN`。`PASS` 写成 `held` / `title`，`UNKNOWN` 写成 `thin` / `material`。失败、超时或 JSON 不合格则全部 `thin`。`poll.prefilter` 出厂 true；false 时不发请求，无材料一律 `thin`。这次调用不占每源 3 条，也不计入 `poll.max_model_calls_per_run`，账记 `prefilter`。`refresh_title_holds` 不再把旧的 `thin` 行升成 `held`，也不调用模型。固定短语表 `title_on_task` 删除。明显的软标题仍可由 `_SOFT_TITLE` 标成 `thin` / `soft`，这不判断任务相关。

`goal_readings.score_struct` 是第 22 版唯一新增列，默认 `{}`。新稿在同一次评分里写入 `schema=1`、`relevance`、`item_kind`、`evidence_ok`、`basis`。相关性不写入 `analyses.attributes`。旧行不改。代码要读相关性或否定约束时只读 `score_struct`。灾害任务继续把 `basis` 写入已有的 `score_basis`，`_cap_threat_score` 仍只读这个字段。

写作仍是一次请求，输出仍是四个字段。系统文本来自 `prompts/write/translate.md` 或 `prompts/write/brief.md`，规则用片段引入。`poll.brief_min_score` 出厂 0。`poll.mend_wording` 出厂 false；打开后只替换命中的产品用词，失败保留原译文。

`src/news_board/merge.py` 只定义投影接口。关闭时返回空列表。`poll.py` 不引用它。`merge` 仍登记为关闭，不挪到 `render` 之前。不登记 `heat` 和 `report`。不建事件、热点、日报、读者表，不加 `public_id`。

本轮读过、写过、保持不动的字段：

- `items`：材料门只读 `body_status`、`body_text`、`summary`、`title`、`text_cohort`。不改 URL，不把 `source_url` 或 `canonical_url` 写成 `publisher_url`。
- `analyses`：写作仍写标题、要点、`brief_grade`、两个哈希和 `text_state`。不再把新稿的分数和理由写进这里。`attributes` 仍是这条新闻共用的 JSON。
- `goal_readings`：评分仍写状态、分数、理由、主题、`score_basis` 和两个哈希，并新增 `score_struct`。`thin`、`held`、`ok` 的含义不变。
- 出口门槛和阅读筛选档位留在配置，不写进模型输入。

四个未启用模块的契约：

- 事件输入是 `item_id`、`goal_id`、分数、`score_struct` 和 `published_at`。同一 `(goal_id, item_id)` 至多进一个事件。删事件不删新闻。稳定编号将来独立；收藏用 `type=item` 加 `canonical_url`，`items.id` 只作提示。
- 热点依赖事件，不替换 1 到 100 的分数。
- 日报只读已写好的标题和要点，按北京时间分日，存储用 UTC，不反向改新闻。
- 读者状态不入库。键前缀 `news-reader-state-v1`。记录版本 1 按 `canonical_url` 合并，后来的 `saved_at` 获胜。对象类型先只允许 `item`。

光储入库词门仍在入库侧，不并进这次评分。阅读页新闻卡、占位收藏按钮、产品侧栏和底座不改。

## 后果

新稿的评分回执带 `score_struct`。历史行保持 `{}`，不回刷。改规则片段会改变此后新请求的 `prompt_hash`。`prompts/events/` 里的文件没有生产调用。
