# 新闻看板设计

2026-11-09

产品需求以 `prd.md` 为准。表结构见 `db.md`，命令和报文见 `api.md`，页面见 `ui.md`。本文只说明链路、分层和失败时怎样继续。

## 实现目标

第一阶段的运行路径是四步：读 RSS，用确定性 HTML 解析取正文，请 NewAPI 解析一次，写入 SQLite 并导出看板。网页列表、NewsNow、预警专用源和钉钉不在这条路径里。

## 和老项目的关系

老项目 `disaster_news_scraper` 继续留在原目录，本设计不修改它。新项目只借鉴已经验证过的判断。

继续使用的判断：

- 新闻价值用 1 到 5 分表示。大面积停电提高储能相关判断。科普、日常天气预报、演练和旧闻压到 2 分及以下。冲突新闻按基础设施和停电影响打分。
- 国家指受影响的国家，用 ISO 两位代码，判断不了记为 UN。媒体所在国不算受灾国。
- 模型走 Bluetti NewAPI。顺序、重试和 JSON 字段见 `api.md`。
- 正文用普通 HTTP 和 HTML 解析取得。模型不负责把网页抓下来。
- 展示时区用 Asia/Shanghai。库里存 UTC。

第一阶段不带进来的部分：

- Excel、钉钉部门推送、市场分表，以及按市场丢弃外国新闻。看板用筛选代替分发。
- 关键词预过滤，以及让模型自动补关键词。主题是否相关，交给源的选择和分数。
- 标题先打分、摘要再打分、正文再打分这套多次调用。一篇新文章只调用一次。
- ScrapeGraphAI。正文提取保持为普通 HTTP 加 HTML 解析，不留该类接口。决定见 `adr/0002-exclude-scrapegraphai.md`。
- Playwright 与 Cloudflare 浏览器配置档。
- 按市场拆开的抓取脚本，以及先推送、后抓取其余市场的顺序。看板没有这个时间窗口问题。
- 把密钥写进代码。

## 方案

比较过三种做法。

第一种是每次轮询直接生成 HTML，不留数据库。实现最短，但去重、失败重试和历史筛选会散落在文件里。

第二种是常驻一个网站，页面随时向服务要数据。筛选和刷新更灵活，第一阶段却要维护进程、端口和部署。当前读者只是每天看一次结果，不需要这条复杂度。

第三种是 SQLite 保存全部事实，轮询结束时导出一份自包含 HTML。定时任务只跑一个命令。看板可以拷走、离线打开。重跑不会产生重复新闻。这是第一阶段采用的做法，记录在 `adr/0001-sqlite-static-board.md`。

以后如果需要多人同时打开、按部门推送，在同一数据库上加出口，不另做一条抓取链路。

## 第一阶段范围

只接主题已经收窄的文章 RSS。综合新闻源先不接。ANSA、NHK、NOS 这类源里有大量与灾害无关的稿件，接进来会把看板和 NewAPI 配额都占满。

| 源 | 地址 |
|---|---|
| ERCC Echo Flash | `https://erccportal.jrc.ec.europa.eu/API/ERCC/EchoFlash/GetEchoFlashItemsRss` |
| France24 天气 | `https://www.france24.com/en/tag/weather/rss` |
| The Local 天气 | `https://feeds.thelocal.com/rss/de/weather` |
| Fox Weather 新闻 | `https://www.foxweather.com/rss.xml?category=weather-news` |
| Fox Weather 极端天气 | `https://www.foxweather.com/rss.xml?category=extreme-weather` |

AEMET 的全国预警 RSS 能打开，但条目指向 CAP 文件和压缩包，不是新闻文章。Meteoalarm 的旧 RSS 已停更。它们属于预警源，不走文章正文提取。网页列表和 NewsNow 仍然没有可替代的文章 RSS。这些都留在后面的阶段。

每个源每次最多处理该源最新 30 条。更老的、已经滚出订阅窗口的稿件不再补抓。

## 看板

生成文件是 `var/board.html`。分组、卡片、筛选和空状态见 `ui.md`。分数只影响排序和筛选，不决定这条新闻是否入库。

## 轮询链路

默认定时为每天 08:00（Asia/Shanghai）跑一次。命令本身可以随时手跑。同一天多跑几次是安全的，已成功的链接会跳过。以后若要改成每小时，只改调度频率。

```mermaid
flowchart TD
  tick[定时或手动执行 poll] --> load[读取 feeds.yaml]
  load --> run[记下一次运行]
  run --> rss[逐源抓取 RSS]
  rss --> item[规范化为标题、链接、时间、摘要]
  item --> known{这个链接已经成功分析过?}
  known -->|是| next[处理下一条]
  known -->|否| page[抓取文章 HTML]
  page --> text[抽出正文，失败则改用 RSS 摘要]
  text --> llm[NewAPI 解析一次]
  llm --> save[(写入 SQLite)]
  save --> next
  next --> render[用库渲染 var/board.html]
```

单源抓取失败时记下错误，继续下一源。单篇正文失败时用摘要完成解析，并把正文状态标成不完整。模型失败时保留条目，下次轮询重试这一篇。

## 数据

SQLite 文件是 `var/board.sqlite`，是唯一事实来源。HTML 只是它的一种读法。表、字段和规范链接见 `db.md`。成功的解析在条目未变时不覆盖。

## NewAPI 的边界

一篇新文章只调用一次。这一次同时得到受灾国家、中文标题、中文摘要、分数和储能判断。输入是 RSS 标题，加上正文；没有正文时用 RSS 摘要。报文、模型顺序和退出码见 `api.md`。

评分看事件本身。外国事件留在看板里，由筛选查看。没有密钥时仍保存 RSS 条目并渲染看板。

## 文件分层

```
news_board/
  README.md                 入口，不重复架构
  CONSTITUTION.md           规则
  DEVLOG.md                 变更
  docs/design.md            链路与失败行为
  docs/db.md                表结构
  docs/api.md               命令与报文
  docs/ui.md                看板界面
  docs/test/                计划、用例、报告
  feeds.yaml                源清单
  src/news_board/
    poll.py                 编排：按顺序调用下面各层
    feeds.py                RSS 抓取与条目规范化
    extract.py              HTML 正文提取
    analyze.py              NewAPI 调用与 JSON 校验
    store.py                SQLite 读写
    render.py               由数据库生成 HTML
  templates/board.html      看板模板
  tests/                    与上面各层对应的测试
  var/                      数据库、生成的 HTML、日志，不进版本库
```

`poll.py` 可以调用其余模块。`feeds.py` 不写数据库，`analyze.py` 不抓网页，`render.py` 不访问网络。

## 失败与重跑

| 情况 | 结果 |
|---|---|
| 某个 RSS 打不开 | 该源记失败，其他源继续，看板仍用库里已有新闻渲染 |
| 正文打不开 | 用 RSS 摘要解析，条目标成正文不完整 |
| 模型超时或 429 | 按次数重试，然后换下一个模型 |
| 模型拒绝请求或返回坏 JSON | 条目保留，标成解析失败，下次重试 |
| 进程中途停下 | 已提交的条目还在。下次从尚未成功的链接继续 |
| 定时任务当天没跑 | 页脚的最近成功时间停在上一天，读者能看出来 |

日志放在 `var/logs`，保留 14 天。日志里不记录密钥和完整提示词。

## 怎样算第一阶段做完

完成标准以 `prd.md` 的验收为准。用例和执行记录分别见 `test/tc.md`、`test/tr.md`。默认自动测试不访问网络，也不调用真实模型。

## 后面的阶段

这里只留顺序，不提前设计细节。进入下一阶段前，先改本文件的范围，再写代码。

1. 预警源。AEMET CAP 和 Meteoalarm Atom 各自解析成预警条目，不假装成新闻正文。
2. 仍没有文章 RSS 的网页列表，以及 NewsNow。每接一个站点单独加提取规则。
3. 综合新闻源。接入前先有一层便宜的相关性判断，避免无关稿件进入正文抓取。
4. 从同一数据库导出钉钉或部门摘要。不恢复第二套抓取和另一份表格。
