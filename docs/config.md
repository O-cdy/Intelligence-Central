# 配置说明

日期：2026-11-09

程序先读仓库根目录的 `config.yaml`。本机若有 `var/overlay.json`，再用它覆盖源、模型订阅和计划。评分提示词写在目标任务上。每个订阅的密钥写在 `var/model-keys.json`。不从命令行接收源地址、模型或路径。字段以本文为准，出厂取值在 `config.yaml`。

## 两处配置

| 内容 | 放在 |
|---|---|
| 源、路径、条数上限、超时、模型名单、时区 | `config.yaml`，可提交 |
| 控制台改过的源、模型订阅和计划 | `var/overlay.json`，不提交。`feeds` 或 `endpoints` 为 `null` 时仍用出厂清单。`tasks` 为 `null` 或缺失时仍是出厂计划「每日轮询」：每天北京时间 08:00，全部启用中的源。`prompts` 即使还在文件里，也不再参与解读 |
| 订阅密钥 | `var/model-keys.json`，按订阅分开，不提交 |

`config.yaml` 里不写密钥。程序不读取 `.env` 文件。控制台和 `python -m news_board poll` 用的密钥都在 `var/model-keys.json`。未知字段视为配置错误，命令退出码 2，不开始抓取。缺文件同样退出码 2。翻译和要点的出厂文字在 `prompts/translate.md`、`prompts/brief.md`。轮询始终用这两份。评分出厂文字在 `prompts/score.md`，目标任务自己的评分提示词留空时用这份。

到点抓取、补跑和登录启动见 `design.md` 的「轮询链路」。时刻不写在 `config.yaml` 里。计划写在本机 overlay 的 `tasks`。`tasks` 为 `null` 或缺失时，仍是出厂计划「每日轮询」，每天北京时间 08:00。`timezone` 的取值 `Asia/Shanghai` 就是北京时间。静态看板上不放计划。

## 源怎样进数据库

`feeds` 是期望清单。每条可以带 `kind`，不写时当作 `rss`。当前只注册了 RSS / Atom。同目录的 `data/source-feeds.yaml` 若存在，会接在这份清单后面。地址或编号已经在 `config.yaml` 里的不重复加入。这份附加清单来自 World Monitor 的 `src/config/feeds.ts`：各家 RSS，以及其中的 Google News 搜索 RSS。一种语言有多条地址时只取英文。代理地址不入库，入库的是源站地址。`var/overlay.json` 的 `feeds` 仍为 `null` 时，轮询用的是合并后的整份。每次轮询按 `id` 写入或更新 `feeds` 表的名称、地址和是否启用。从清单里去掉的 id 只把 `enabled` 设为 0，不删除已有新闻。已成功的解析不因源地址变更而重算。不认识的 `kind` 只让该源失败，其他源继续。

同一规范链接再次出现时，可以更新 RSS 标题和摘要，不覆盖 `analyses.status` 为 `ok` 的行。

## 网络

`http.proxy` 为空时直连。只使用这一个代理地址，不为每个域名单独记代理。每个 URL 在一次运行里只请求一次。

## 正文

先去掉脚本和样式，再优先取 `article`、`main`、`[itemprop=articleBody]` 的文字，否则取 `body`。短于 `extract.min_chars` 视为没取到正文，改用 RSS 摘要，并把 `body_status` 标成 `partial`。送给模型的文本不超过 `extract.max_chars`。第一阶段不为单个站点增加提取器。

## 看板

`board.title` 是页面标题。`board.recent_days` 是打开页面时的默认日期长度，含今天。`board.page_size` 是列表每页条数。页面只带最近 `board.export_days` 日（含今天，按北京时间）的条目，日期筛选只改变窗口内的可见范围。`board.export_days` 可选，默认 30，应不小于 `recent_days`；条目年龄按发布时间、缺时退回源更新时间、再缺退回入库时间判断，三个时间都没有的条目保留。更早的新闻仍在库里，只是不导出。`board.attribute_filters` 列出要在看板上做下拉筛选的扩展属性键，选项来自当前快照。出厂是空列表，主题筛选用标签下拉，不在这里写行业。`board.flag.enabled` 为真时，页面用 `board.flag.label` 显示旧的 `storage_positive` 标记；关掉后，这个旧标记的筛选、角标和占比都不出现。出厂关掉。事件标签来自数据库，不写在这里。分数下拉按当前目标任务打出的分数设下限，默认不限。版面见 `ui.md`。评分用词写在各条目标任务上，源清单不决定产品只看哪一个行业。

## 模型

一个订阅有自己的根路径、密钥、多个模型，以及自己的超时、`max_tokens`、`temperature` 和重试次数。新建订阅时，这四项预填 `newapi` 里的数值；保存后只作用于这一条。没有密钥的订阅不请求。任务没有打开模型阅读时，新稿只写规则标签，不请求模型。打开之后，每个源每轮最多升级 `poll.model_items_per_feed` 条有发布日期的新稿，已命中规则标签的优先。全部订阅都没有密钥时，排上模型的那几条标成未配置。报文形状和哪些错误要重试，见 `api.md`。打开模型后的请求分两次，报文见 `api.md`。改提示词、源或订阅都不会重跑已经成功的译文，也不会重跑这条目标任务已经成功的解读。
