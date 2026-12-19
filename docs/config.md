# 配置说明

日期：2026-12-02

程序先读仓库根目录的 `config.yaml`。本机若有 `var/overlay.json`，再用它覆盖源、模型订阅和计划。评分提示词写在目标任务上。每个订阅的密钥写在 `var/model-keys.json`。不从命令行接收源地址、模型或路径。字段以本文为准，出厂取值在 `config.yaml`。

## 两处配置

| 内容 | 放在 |
|---|---|
| 源、路径、条数上限、超时、模型名单、时区 | `config.yaml`，可提交 |
| 控制台改过的源、模型订阅和计划 | `var/overlay.json`，不提交。`feeds` 或 `endpoints` 为 `null` 时仍用出厂清单。`tasks` 为 `null` 或缺失时仍是出厂计划「每日轮询」：每天北京时间 08:00，全部启用中的源。`prompts` 即使还在文件里，也不再参与解读 |
| 订阅密钥 | `var/model-keys.json`，按订阅分开，不提交 |

`config.yaml` 里不写密钥。程序不读取 `.env` 文件。控制台和 `python -m news_board poll` 用的密钥都在 `var/model-keys.json`。未知字段视为配置错误，命令退出码 2，不开始抓取。缺文件同样退出码 2。写作来自 `prompts/write/`。不请求全文。目标任务自己的评分提示词留空时，用 `prompts/score/appendix-<任务>.md`。

`outlet.enabled` 为真且 `outlet.url` 非空时，轮询结束把已经打完分、达到 `outlet.min_score`（出厂 80，允许 1 到 100）、还没送出的条目 POST 到这个地址。每个任务每次最多 5 条。地址留空或开关关掉时不发送。不另抓，不另译。

到点抓取、补跑和登录启动见 `design.md` 的「轮询链路」。时刻不写在 `config.yaml` 里。计划写在本机 overlay 的 `tasks`。`tasks` 为 `null` 或缺失时，仍是出厂计划「每日轮询」，每天北京时间 08:00。`timezone` 的取值 `Asia/Shanghai` 就是北京时间。静态看板上不放计划。

## 源怎样进数据库

`feeds` 是期望清单。每条可以带 `kind`，不写时当作 `rss`。已注册的类型是 `rss`、`html_list`、`json_list`、`push`、`browser_list`。`html_list` 可以用 `list_item` 和 `list_summary` 指定列表和摘要；接入前的预览读前 20 条标题，不入库。`json_list` 用 `json_items`、`json_title`、`json_link`、`json_summary`、`json_body`、`json_published` 这些点路径。`push` 不在轮询里打开页面，由 `python -m news_board push <源 id> <json 文件>` 入库；正文够长就写入 `body_text`，不再打开原文。`browser_list` 仍关闭，轮询不抓它。`open_page` 为真才在评分前打开原文页。同目录的 `data/source-feeds.yaml` 若存在，会接在这份清单后面。地址或编号已经在 `config.yaml` 里的不重复加入。这份附加清单来自 World Monitor 的 `src/config/feeds.ts`：各家 RSS，以及其中的 Google News 搜索 RSS。一种语言有多条地址时只取英文。代理地址不入库，入库的是源站地址。`var/overlay.json` 的 `feeds` 仍为 `null` 时，轮询用的是合并后的整份。每次轮询按 `id` 写入或更新 `feeds` 表的名称、地址和是否启用。从清单里去掉的 id 只把 `enabled` 设为 0，不删除已有新闻。已成功的解析不因源地址变更而重算。不认识的 `kind` 只让该源失败，其他源继续。

同一规范链接再次出现时，可以更新 RSS 标题和摘要，不覆盖 `analyses.status` 为 `ok` 的行。

## 网络

`http.proxy` 为空时直连。只使用这一个代理地址，不为每个域名单独记代理。每个 URL 在一次运行里只请求一次。

`http.max_response_bytes` 可选，默认 10000000（约 10MB），是单次 HTTP 响应解压后的字节上限。超过上限算这次请求失败：订阅失败记错误继续下一源，正文失败改用 RSS 摘要。解压过程也按这个上限截断，防压缩炸弹。

## 正文

先去掉脚本、样式，以及导航、页眉、页脚、侧栏和对话框。抽取按层尝试：`[itemprop=articleBody]`、`article`、`main`，然后是 JSON-LD 里的 `articleBody`，最后是一段本地的可读性抽取。大段都是很短的行时视为菜单，不当成正文。整页都是校验，或抽出的层只是其他稿的标题和导语，也记成 `menu`，正文留空，也不保存这一页的图片。短于 `extract.min_chars` 也不当成正文。成功时 `body_status` 为 `ok`，`body_via` 记下抽到的层：`feed`、`itemprop`、`article`、`main`、`jsonld`、`readability` 或 `push`。失败分开记：`request_failed`、`blocked`、`short`、`menu`。请求失败下一轮可以再试。被拦截、太短、像菜单不再改写成一个空的 `partial`。同一主机连续三次请求失败，这一轮剩下的页面先停。订阅里的 `content:encoded` 或 Atom `content` 够长且不像菜单时，直接当作正文，`body_via` 为 `feed`，不再打开链接。

谁打开原文页，写在源的 `open_page`。出厂打开 `ai_huggingface`、`ai_deepmind`、`ai_mistral`，以及储能冒烟的 `wm_energy_crisis_and_shortages`、`wm_pipelines_and_chokepoints`、`wm_nuclear_energy`。这一步在 `rule_tags` 之后、`score` 之前，名字是 `fetch_body`。它不翻译，也不占 `poll.model_items_per_feed`，也不占 `poll.max_model_calls_per_run`。只处理本轮库里 `text_cohort = 1`、正文还是 `missing` 或 `request_failed` 的稿。每个源每轮最多处理 `poll.max_items_per_feed` 条，按发布时间新的在前。这不占评分的 3 条。`open_lede` 仍不启用，不为补要点打开网页。旧的 `partial` 不回刷。

谷歌新闻文章链接不把壳页当正文。token 里能直接看到站外 `https` 地址就用它。看不到时，只读壳页上的 `data-n-a-ts` 和 `data-n-a-sg`，再向 `batchexecute` 换出版方地址，然后只抓出版方。换到的地址仍是谷歌，或响应里没有地址，记 `short`，`body_via` 仍为空。换地址的请求失败不记 `short`，该行保持 `missing`；连续 3 次失败后，本轮其余谷歌新闻条目不再换，下一轮还可以再试。`canonical_url` 和阅读页外链仍是订阅链接。

新稿没有正文、也没有够长且不像菜单的导语时，不调用评分。标题本身明确相关的写成 `held`，`error` 为 `title`，阅读页显示待补，不占每源 3 个名额。对不上标题词的写成 `thin`，`error` 为 `material`。这和评分失败、未配置、预算中止不是同一种状态。灾害&地缘政治任务上，标题明显是软新闻时同样不打分，`error` 为 `soft`，不占每源 3 个名额。`text_cohort` 为 0 的旧稿仍按原来的评分路径，不改已有分数。

任务上的 `translate_model`、`translate_prompt`、`brief_model`、`brief_prompt` 仍是预留列。轮询不读，控制台不再编辑。评分模型和评分提示词照常生效。

## 看板

`board.title` 是页面标题。`board.recent_days` 是打开页面时的默认日期长度，含今天。`board.page_size` 是列表默认每页条数。阅读页分页栏可以改成 10、20 或 50，不改这份配置；和默认不同时地址记 `size=`。页面只带最近 `board.export_days` 日（含今天，按北京时间）的条目，日期筛选只改变窗口内的可见范围。`board.export_days` 可选，默认 30，应不小于 `recent_days`；条目年龄按发布时间、缺时退回源更新时间、再缺退回入库时间判断，三个时间都没有的条目保留。更早的新闻仍在库里，只是不导出。`board.attribute_filters` 列出要在看板上做下拉筛选的扩展属性键，选项来自当前快照。出厂是空列表，主题筛选用主题下拉，不在这里写行业。`board.flag.enabled` 为真时，页面用 `board.flag.label` 显示旧的 `storage_positive` 标记；关掉后，这个旧标记的筛选、角标和占比都不出现。出厂关掉。事件主题来自数据库，不写在这里。分数下拉按当前目标任务打出的分数筛选，默认不限。预设见 `ui.md`。选了下限时，选「全部」则任一任务达到下限就显示。地址里不写 `min`，或写成 `min=any`，都是不限。地址里不写 `goal`，或写成 `goal=all`，都是「全部」；即使只启用一个目标任务，也不再自动落下该任务。版面见 `ui.md`。评分用词写在各条目标任务上，源清单不决定产品只看哪一个行业。

## 模型

一个订阅有自己的根路径、密钥、多个模型，以及自己的超时、`max_tokens`、`temperature` 和重试次数。新建订阅时，这四项预填 `newapi` 里的数值；保存后只作用于这一条。没有密钥的订阅不请求。任务没有打开模型阅读时，新稿只写规则标签，不请求模型。打开之后，每个源每轮最多评分 `poll.model_items_per_feed` 条。先是这一轮窗口里还没打过分、且有发布日期、并且新稿已经有正文或合格导语的稿，已命中规则标签的优先。补正文不占这几条。共用文字另一次请求，也不占这几条。`poll.feed_concurrency` 是同时拉多少个订阅，`poll.model_concurrency` 是同时发多少个模型请求，出厂分别是 8 和 2。`poll.max_model_calls_per_run` 是这一轮模型 HTTP 请求的总帽，出厂 0 表示不加总帽，只受每个源的 `poll.model_items_per_feed` 限制。`poll.prefilter` 出厂 true：没有正文也没有合格导语时发一次标题预筛，不占 3 条评分名额，也不计入这个总帽。设为 false 时，无材料一律 `thin`，不发请求。`poll.mend_wording` 出厂 false。设为 true 时，中文标题或要点命中 `prompts/write/wording.md` 才多发一次用词修补，失败保留原译文。`poll.brief_min_score` 出厂 0，保持现在的要点规则；大于 0 时，罩住这篇的启用任务里最高分低于门槛则只译标题。门槛不写进模型输入。出口 `outlet.min_score` 仍只在配置里。大于 0 且达到上限后，余下的模型步骤跳过，记入 `poll_runs.budget_stopped` 和 `poll_run_accounts` 的 `model_budget`，不记成模型失败，已经写下的分数和译文保留。都不重新打分。全部订阅都没有密钥时，排上模型的那几条标成未配置。报文形状和哪些错误要重试，见 `api.md`。打开模型后，打分是一次，标题和手头的文字合在另一次里。只翻译标题时不读要点提示词。报文见 `api.md`。改提示词、源或订阅不会重跑已经写成的要点，也不会重跑这条目标任务已经成功的分数。导语仍可以在正文取到后替换一次。

步骤是否启用不写进 `config.yaml`，以免未知字段或随意开关造成静默跳过。归并步骤在代码里登记并默认关闭，见 `design.md`。
