# 配置说明

日期：2026-11-09

程序先读仓库根目录的 `config.yaml`。本机若有 `var/overlay.json`，再用它覆盖源、接口和提示词。密钥先看环境变量，空了再看 `var/api-key`。不从命令行接收源地址、模型或路径。字段以本文为准，出厂取值在 `config.yaml`。

## 两处配置

| 内容 | 放在 |
|---|---|
| 源、路径、条数上限、超时、模型名单、时区 | `config.yaml`，可提交 |
| 控制台改过的源、接口和三段提示词 | `var/overlay.json`，不提交。`feeds` 为 `null` 时仍用出厂源清单 |
| API 密钥 | 环境变量优先，见 `.env.example`。为空时读 `var/api-key`。两处都不提交 |

`config.yaml` 里不写密钥。程序不读取 `.env` 文件，变量要由终端或计划任务注入。未知字段视为配置错误，命令退出码 2，不开始抓取。缺文件同样退出码 2。

调度时刻不在这个文件里。每天北京时间 08:00 由操作系统执行 `python -m news_board poll`。要改频率，只改系统任务。`timezone` 的取值 `Asia/Shanghai` 就是北京时间。

## 源怎样进数据库

`feeds` 是期望清单。每次轮询按 `id` 写入或更新 `feeds` 表的名称、地址和是否启用。从清单里去掉的 id 只把 `enabled` 设为 0，不删除已有新闻。已成功的解析不因源地址变更而重算。

同一规范链接再次出现时，可以更新 RSS 标题和摘要，不覆盖 `analyses.status` 为 `ok` 的行。

## 网络

`http.proxy` 为空时直连。只使用这一个代理地址，不为每个域名单独记代理。每个 URL 在一次运行里只请求一次。

## 正文

先去掉脚本和样式，再优先取 `article`、`main`、`[itemprop=articleBody]` 的文字，否则取 `body`。短于 `extract.min_chars` 视为没取到正文，改用 RSS 摘要，并把 `body_status` 标成 `partial`。送给模型的文本不超过 `extract.max_chars`。第一阶段不为单个站点增加提取器。

## 看板

`board.title` 是页面标题。`board.recent_days` 是打开页面时的默认日期长度，含今天。`board.page_size` 是列表每页条数。页面里仍然带上库中全部条目，日期筛选只改变可见范围。`board.attribute_filters` 列出要在看板上做下拉筛选的扩展属性键，选项来自当前快照。`board.flag.enabled` 为真时，页面用 `board.flag.label` 显示 `storage_positive` 这个标记；关掉后，筛选、角标和占比都不出现。高分继续用分数列筛选。版面见 `ui.md`。评分用词和源清单决定这一份内容的主题。

## 模型

名单、超时、`max_tokens`、`temperature` 和重试次数先读 `newapi`，控制台保存过则用覆盖值。密钥为空时不请求模型。接口根路径先看 `NEWSBOARD_NEWAPI_BASE`，空则用控制台里的根路径，再空则用 `default_base_url`。报文形状和哪些错误要重试，见 `api.md`。轮询把三段提示词合成一次请求。改提示词或源都不会重跑 `status` 为 `ok` 的文章。
