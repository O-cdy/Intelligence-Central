# 接口说明

日期：2026-12-02

第一阶段没有供看板调用的 HTTP 服务。打开 HTML 不需要联网。本文说明这些实际存在的约定：命令、本机控制台接口、NewAPI、模型返回的 JSON。报文以本文为准。调用时机见 `design.md`。

## 命令

```text
python -m news_board poll
python -m news_board poll drain
python -m news_board admin
```

| 退出码 | 含义 |
|---|---|
| 0 | 看板已写出。个别源失败也返回 0，失败记在 `poll_run_feeds` |
| 2 | 配置无效、锁被占用，或看板与数据库没有写完 |

`admin` 只监听 `127.0.0.1:8766`，提供本机控制台。端口被占用或配置无效时退出码 2。它不接受命令行参数。`poll` 不接受覆盖源地址、模型或密钥的命令行参数。运行参数先读 `config.yaml`，再套本机 `var/overlay.json`。普通 `poll` 先按 `poll.feed_concurrency` 并行拉订阅并在主线程入库，再按登记顺序评分，然后给新稿写共用文字。打开导语页这一版跳过。`poll drain` 不拉订阅，只重复评分和共用文字，直到这一轮没有新的分数和标题。到点任务不走 drain。抓取按订阅的先后，再按该订阅里的模型先后，向该订阅自己的根路径发请求。没有密钥的订阅不参与。打开控制台时的状态接口不带密钥；点「显示」才读取该订阅的密钥。配置错误时退出码 2。命令行 `poll` 拿不到轮询锁时也是退出码 2，不开始抓取。

默认时刻仍是北京时间 08:00，由正在运行的控制台进程执行，不是由用户编辑操作系统任务。关掉浏览器不停钟，关掉进程才停。补上的只是当前这一档：每天的计划可以在当天这个时刻之后补，每小时的计划只补这一小时，而且 `task_fires` 里还没有这一行。前一天、上一小时不补。本进程已经在抓取时，两个立刻跑的接口马上返回「上一次还在跑」，不等待；进程内的钟也不等，这一档留到下一次检查。另一进程占着轮询锁时，这两个接口仍马上返回「已开始抓取」，忙的那句随后出现在 `poll_status.message`；进程内的钟不写 `task_fires`，下次再试。这一档一旦写入，运行失败，或者进程在写入之后停掉，下次起来都不再跑。`status` 为 `ok` 的文章不重算。「登录后自动运行」往当前用户的启动文件夹写一条命令，该用户登录时才跑，不是开机服务。没有人登录时，08:00 不会跑。缺省为开。用户不打开任务计划程序。计划写在本机 overlay 的 `tasks`。`tasks` 为 `null` 或缺失时仍是出厂计划「每日轮询」：每天 08:00，全部启用中的源。日程是每天、每个工作日、每小时，不是 cron 文本。静态看板上不放计划。手动仍可执行 `python -m news_board poll`。

## 本机控制台接口

这些接口只在 `127.0.0.1:8766`。每个请求先查 Host：必须是 `127.0.0.1:8766` 或 `localhost:8766`；带 Origin 头时必须是 `http://` 加这两个地址之一。不满足的回 403，报文 `{"ok": false, "error": "只接受本机控制台页面的请求"}`，GET 和 POST 都一样。

`GET /api/state` 增加 `tasks`（含 `next_text` 和 `last_status`）、`goals`、`indicators`、`job_types`、`launch_at_login`、`login_launch_supported`、`poll_status`、`runs`。`login_launch_supported` 为假时页面隐藏「登录后自动运行」。`runs` 是最近 8 次，含每个源的 `status`、`error`、`error_class`、`item_count`，以及这一轮的 `accounts`、`undated_count`、`budget_stopped`。`accounts` 的桶名与 `db.md` 的 `poll_run_accounts` 一致。`poll_status` 含 `running`、`stopping`、`message` 和 `progress`。`progress` 有当前源、第几个源、第几条、`step`，以及已用掉的模型请求次数和总帽（总帽为 0 时表示不加总帽）。接口不返回提示词正文或密钥。数据库在控制台启动时初始化一次，读状态不再触发写库。

`POST /api/tasks` 新建定时计划。`POST /api/tasks/update` 修改。`POST /api/tasks/disable` 停用。`POST /api/tasks/delete` 只删计划。定时计划只决定何时跑，不再用它上面的源勾选过滤这一轮。

`POST /api/goals` 新建目标任务。`POST /api/goals/update` 修改。`POST /api/goals/disable` 停用。`POST /api/goals/enable` 重新启用。`POST /api/goals/delete` 删除。`default` 不能删。请求体含名称、源、地点、主题，以及翻译、要点、评分各自的模型和提示词。`read_with_model` 为真时，这个任务才评分；缺省和已有任务都是关。`wants_brief` 为真时，地区罩住的新稿才在共用文字里写要点。更新请求没带 `wants_brief` 时不改已有值。新建没带时写成关。范围空着表示不限制。启用且源名单为空时，新建、修改和启用要求请求体带 `confirm_all_feeds: true`，否则拒绝并说明将抓全部启用源；控制台页面先弹可视确认，确认后才带上这个标记。主题指标可以带 `terms`，一行一个命中词。

`POST /api/indicators` 新建或修改一条指标。`POST /api/indicators/retire` 停用。`POST /api/indicators/delete` 删除。有下级、已经被解读使用，或已有新闻用这个地点时，删除被拒绝，只能停用。

`POST /api/tasks/run` 立刻跑，不占用定时档期。抓哪些源看启用中的目标任务，不看定时计划里旧的源范围。

`POST /api/poll` 立刻跑。这一轮的源是启用目标任务所点名的源的并集；某个启用任务的源范围为空时，这一轮包含全部启用中的源。同一个源、同一篇正文只取一次。`POST /api/poll/stop` 让当前这一轮在正在处理的那一条结束后暂停。没有在抓取时返回「现在没有在抓取」。暂停后的运行状态是 `paused`。某个目标任务自己的解读已经成功时，不再为它重算。共用解析已经成功时，地点和旧稿也不改。下一次立即抓取从还没有成功解读的任务继续。

`POST /api/launch` 的请求体是 `{enabled: true/false}`。

`POST /api/poll` 和 `POST /api/tasks/run` 在开始成功后马上返回「已开始抓取」。本进程已经在抓取时，这两个接口马上返回「上一次还在跑」，不等待。进程内的钟也不等，这一档留到下一次检查。另一进程占着轮询锁时，这两个接口仍先返回「已开始抓取」，忙的那句随后出现在 `poll_status.message`。进程内到点拿不到文件锁时不写 `task_fires`，下次再试。`POST /api/tasks/run` 把该计划的 id 写入 `poll_runs.task_id`，`trigger` 为 `manual`。概览里的立即抓取和命令行 `poll` 的 `task_id` 为空。

## 环境

变量名和默认接口根路径见 `config.md`。密钥为空时不发起模型请求，新条目仍入库，`analyses.status` 为 `unconfigured`，命令继续渲染看板。

## NewAPI

只使用聊天补全。

```text
POST {base}/chat/completions
Authorization: Bearer {key}
Content-Type: application/json
```

`base`、`key`、temperature、max_tokens、超时和重试次数都来自当前这条模型订阅，见 `config.md`。还没单独保存过的订阅使用出厂 `newapi` 数值。报文形状以本文为准。

控制台列出可用模型时，向 `{base}/models` 发 GET，请求头带这把密钥。只取返回里的模型编号。密钥不出现在控制台的响应里。编辑订阅时如果密钥框是空的，用这条订阅已经保存的密钥。

超时和 HTTP 429 对当前模型重试，次数是该订阅自己的重试次数，然后换下一个。HTTP 400、401、403、404、503，以及响应表明模型不存在时，不重试，直接换下一个。评分在目标任务排了模型时按那个顺序换，没排则按订阅顺序。翻译按订阅里的模型顺序换。不请求全文。评分名单用尽时，只把这个目标任务记成 `failed`，不因此取消别的任务已经写下的分数。翻译名单用尽时，这篇不写入共用译文，已经写下的分数保留。

先给每个开着评分、且自己还没有成功解读的目标任务打分。评分系统是展开后的 `prompts/score/selection.md`，任务的 `score_prompt` 作为附录接在后面，不再整份替换。附录为空时用 `prompts/score/appendix-<任务>.md`。没有正文也没有合格导语时，先做一次材料预筛，只接受每个任务 `PASS` 或 `UNKNOWN`；失败则记 `thin`，不回到短语表。这次预筛不占 `poll.model_items_per_feed`，也不计入 `poll.max_model_calls_per_run`，账记在 `prefilter`。`poll.prefilter` 为 false 时不发这次请求，无材料一律 `thin`。评分只占每个源每轮 `poll.model_items_per_feed` 篇。然后给 `text_cohort` 为 1、标题还不能用、且没有停住的新稿发一次共用文字请求，不占这几篇。写作系统来自 `prompts/write/translate.md` 或 `prompts/write/brief.md`，并展开 `prompts/rules/`。有罩住它的启用任务把 `wants_brief` 开着时，库里已有导语就译导语，已有正文就写要点；否则只翻译标题，两段摘要留空。`poll.brief_min_score` 大于 0 时，罩住这篇的启用任务里最高分低于门槛则只译标题。`poll.mend_wording` 出厂关闭；打开后，中文命中 `prompts/write/wording.md` 才再发一次用词修补，失败保留原译文，不计入评分桶。这一版不打开导语页，也不把已有导语再升级成正文。打分用库里的正文，否则用导语或原题，这一段不打开链接。关掉评分后不再为新稿发评分请求，旧分数还在，规则解读仍让新稿出现。没有密钥或预算中止时不把共用文字写成 `stopped`。模型已经返回、标题仍不能用，或这次应当写要点却是空的，才写成 `stopped`，下一轮不再请求。不请求全文。已有的 `analyses.body_zh` 保留，新稿留空。`var/overlay.json` 里的 `prompts` 不参与解读。字段名单和 `{title}`、`{content}` 由程序补上。送入长度不超过 `extract.max_chars`。提示词不写入日志。每次实际送出的提示词计算 SHA-256，与模型规格哈希一并写入对应的 `goal_readings` 或 `analyses` 行。达到 `poll.max_model_calls_per_run` 而跳过的调用不写失败解读，只增加预算中止计数。成功的共用文字记 `translate_ok`；这次带了要点再记 `text_with_brief`。评分成功仍记 `model_ok`。

响应只读取 `choices[0].message.content`。从中解析一个 JSON 对象。前后若有多余文字，先取出第一个完整对象；取不出或校验失败，按坏 JSON 处理。

## 模型 JSON

翻译这一次认四个字符串。标题两个必须非空。在写导语或要点时，两段摘要也必须非空。只翻译标题时，两段摘要可以是空字符串。多出来的 `score`、`topics`、`country_code` 被忽略，不因此拒绝。

| 字段 | 类型 | 约束 |
|---|---|---|
| title_zh | string | 非空。中文标题 |
| title_en | string | 非空。英文标题。原文是小语种时必须是英文翻译，不能照抄原文 |
| summary_zh | string | 导语或要点的中文。只翻译标题时为空。要点提示词建议两到四句，大约 80 到 160 字；校验只要求这一次该不该有字 |
| summary_en | string | 导语或要点的英文。只翻译标题时为空。原文是小语种时必须是英文翻译，不能照抄原文 |

评分这一次认分数、理由、主题和结构化字段。`country_code` 被忽略。只有 `tags`、没有 `topics` 时，这一次拒绝。缺 `topics`、`schema`、`relevance`、`item_kind`、`evidence_ok` 或 `basis`，或取值非法，这一次拒绝。

| 字段 | 类型 | 约束 |
|---|---|---|
| schema | integer | 固定为 1 |
| score | integer | 1 到 100。不用 0。无关的打 20 |
| reason | string | 可空。不从这里抽主题 |
| topics | array of string | 在用主题的编号。可以是空数组，不能重复，不能出现词表外的编号。战争和地缘政治可以同时出现 |
| relevance | string | `related`、`unrelated`、`unknown` |
| item_kind | string | `news`、`release`、`research`、`marketing`、`roundup`、`other` |
| evidence_ok | string | `yes`、`no`、`unknown`。`no` 表示材料不支持已经发生或已经采用 |
| basis | string | `happened`、`threat`、`none`，或空字符串。灾害任务把同一值写入 `score_basis` |

少字段、类型不对、分数越界、主题不在词表里，这一次拒绝，不把部分字段写成 `ok`。`storage_positive` 不再是模型字段。

这组字段不包含标题原文、链接、发布时间和国家。前三项只来自源。国家只来自标题对 `data/countries.json` 与 `data/country-aliases.json` 的唯一命中，命不中或不止一个国家时记 `UN`。

## 看板没有接口

`var/board-data.json` 是当次从 SQLite 导出的快照，`var/board.html` 内嵌同一份。筛选在浏览器内完成，不请求本机或远程接口。因此这份 HTML 被拷走后仍然可以筛选和打开原文链接。JSON 不回写数据库。快照覆盖整个导出窗口，必须带上各目标任务的解读状态，不按地址里的 `goal` 预先裁剪。地址不写 `goal`，或写成 `goal=all` 时，阅读页落在「全部」，即使只启用一个目标任务也不自动落下。选中任务时，阅读页用这份快照在本地算出未纳入条数，口径见 `design.md` 的「阅读结果集与深链接」；不新增接口字段，也不把该数字写进地址。
