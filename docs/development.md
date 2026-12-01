# 开发与维护

本文只说明怎样在本仓库里工作。需求见 `prd.md`，实现见 `design.md`。

## 接手时先读

按这个顺序读。`DEVLOG.md` 只记每一次改了什么，不是现行说明。`docs/test/` 里带日期的报告是当时的结果，结论不回改；现行行为以 `prd.md`、`design.md` 和 `api.md` 为准。

1. 下面的「先启动」。阅读页和本机控制台是两个进程。
2. `CONSTITUTION.md` 开头的表。每类说明只有一处，改行为时改那一处，不要在第二份文档里再写一遍。
3. `docs/prd.md` 的第一阶段：做什么、明确不做什么。
4. `docs/design.md` 的模块表和轮询链路。
5. `docs/ui.md` 的版面。要改表、报文或配置时，再打开 `db.md`、`api.md`、`config.md`。

现在阅读页是四张卡片：概览、地图、国家排行、新闻。模型默认关。轮询只发评分，以及一份中英标题和要点，不发全文。`analyses.body_zh` 是旧列，新稿留空，页面不展示。不要停掉 8765 上的阅读页。8766 已经有控制台时不要再开一个。

## 先启动

在仓库根目录开两个终端。当前目录必须是这个仓库，控制台从这里读 `config.yaml`，阅读页也从这里找 `var/board.html`。端口上已经有进程时不要再开一个，直接打开下面的地址。下面的命令是 Windows PowerShell 写法；macOS / Linux 把 `.\.venv\Scripts\python` 换成 `.venv/bin/python`，其余相同。

阅读页是静态文件，由下面这条命令在本机提供：

```powershell
.\.venv\Scripts\python -m news_board serve
```

浏览器打开 http://127.0.0.1:8765/var/board.html 。`var/board.html` 还不存在时，这一页是 404，先在控制台抓一次，或执行一次 `poll`，文件写出后再刷新。浏览器探测调试端口时的 404 不写进终端。

控制台：

```powershell
.\.venv\Scripts\python -m news_board admin
```

浏览器打开 http://127.0.0.1:8766 。终端里会打印「控制台已启动」。这个进程同时负责到点抓取。关掉浏览器不停，关掉这个终端才停。端口被占用时退出码 2，说明已经有一个控制台在跑。

两个进程互不影响。改 `templates/board.html` 之后，阅读页要等看板重新写出才变样，只刷新 8765 看不到新模板。改 `templates/admin.html` 之后，要重启控制台才变样。

`.\.venv\Scripts\python -m news_board poll` 是手动抓一轮，不是启动命令。`poll drain` 只补已经入库、还没写完的稿，不重拉订阅。任务开着模型时会消耗额度。平时用控制台里的「立即抓取」。

虚拟环境还没有时，先做下面的安装。

## 环境

需要 Python 3.11 或更高版本。在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

macOS / Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

日常检查：

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check .
```

推到 GitHub 后，`.github/workflows/ci.yml` 在每次 push 和 PR 时于 Ubuntu 与 Windows、Python 3.11 与 3.13 上跑同样两条检查。测试不访问网络，也不调用真实模型。

虚拟环境和 `var/` 不提交。照 `.env.example` 在终端或计划任务里设置密钥。程序不读取 `.env`。源、路径和上限在 `config.yaml`，说明见 `docs/config.md`。不要把密钥写进配置、代码、测试样本或生成的 HTML。

## 目录

```
src/news_board/     程序。poll 编排，http 是唯一网络访问
tests/              测试
config.yaml         源和运行参数
prompts/            出厂提示词。只有 translate、brief、score 三份
templates/          看板模板和控制台页面
var/                数据库、看板、日志和轮询锁
docs/config.md      配置字段
docs/prd.md         需求
docs/design.md      链路
docs/db.md          数据库
docs/api.md         命令与报文
docs/ui.md          界面
docs/test/          计划、用例、报告
docs/adr/           已定取舍
docs/development.md 本文
```

`poll` 调用其余模块。这些模块之间不互相调用，文件各自收到什么见 `design.md`。这里不再列第二份。

## 改动时改哪份文档

| 你改了什么 | 同时改 |
|---|---|
| 读者能看到的范围、验收、明确不做的事 | `docs/prd.md` |
| 链路、失败时怎样继续、目录职责 | `docs/design.md` |
| 表、字段、去重 | `docs/db.md` |
| 路径、上限、模型名单、源清单 | `config.yaml`，字段说明只改 `docs/config.md` |
| 评分、翻译、要点用词 | `prompts/` 下对应文件是出厂稿。控制台只改目标任务的评分提示词 |
| 命令退出码、报文形状、JSON 字段 | `docs/api.md` |
| 版面、筛选、地图、列表 | `docs/ui.md` |
| 阶段和里程碑 | `docs/prd.md`。不另写一份实现计划 |
| 测试范围、用例、某一次结果 | `docs/test/` 中对应文件。新报告不改旧结论 |
| 一项不再讨论的技术取舍 | `docs/adr/` 新增一条 |
| 安装、测试或仓库约定 | 本文 |
| 以上任何一项 | `DEVLOG.md` 顶部加一条，第一行写 UTC 时间 |

README 只在入口链接或命令变化时修改。

## 老坑

这些是已经踩过、容易再踩的事实。行为正文仍在 `design.md`、`db.md` 和 `config.md`，这里只留索引。

任一启用目标任务的源名单为空，这一轮就抓全部启用源，不只抓试点那十几条。新建任务默认就是空名单。

`published_at` 只在第一次见到时写入，不用更新日期回填。看板上的钟是北京时间。

正文状态不是 `ok` 时，阅读页不展示正文，模型改用 RSS 摘要。导航和菜单式文字不会记成 `ok`。

`analyses` 里旧的分数、`item_tags`，以及目标任务上的翻译和要点字段，阅读和轮询都不读。保存任务时这些字段原样写回，不为它们升库版本。

不要停掉 8765 上的阅读页。8766 已经有控制台时不要再开一个。控制台一启动就检查今天这一档。储能任务和 AI 行业新闻都开着模型。`task_fires` 还没有今天这一档时，重启会立刻抓取并消耗额度。这一档写入之后，就算中途失败，下次起来也不再跑。前几天没跑的档不回补。

页首是标题，不是任务筛选。任务下拉留在筛选栏，样式和其它筛选项一样。选全部时标题写「全球新闻」。

快看和阅读页走同一条筛选结果。地址里 `item=` 优先于 `peek=`。只改地址里的片段，页面不会重新读取。窄屏上的快看按视口高度贴在底部，不按新闻栏自己的高度取百分比。

分数是 1 到 100。模型认为无关、但仍留下的稿是 20。关键词命中了几次，不能写成这个分数。2027-02-24 之前，地址里明确写出的 `min=1` 到 `min=5` 仍按旧的五分制乘 20。

光储保持停用。它的源名单为空时不能启用。空名单会让这一轮改抓全部启用源。入库词只挡源名单里写明的那些源上的新稿，不会因为名单为空就套到全部源。

改 `templates/board.html` 之后，要重写 `var/board.html` 才能在 8765 上看到。不要为了换模板去跑一轮会调用模型的轮询。控制台页面在进程启动时读一次 `templates/admin.html`，改完要重启 8766。

`var/` 里不要留一次性脚本。曾经有过会清空新闻表再轮询的脚本，已经删除。

「登录后自动运行」仅 Windows 有效，把这份仓库的绝对路径写进当前用户启动文件夹里的 `news-board-admin.cmd`。在另一份副本里启动控制台，会把每天的启动指到那一份。其它系统上控制台不显示这个开关。拷走文件夹本身不会改这条命令。

`.venv` 是本机的可编辑安装，里面的路径指向这一份仓库，不能随文件夹拷走。配置里的路径都相对仓库根目录，不使用目录联接。

## 外发

拷到新文件夹时，把整个仓库目录复制过去，包含 `.git`。必须带上的运行数据是 `var/board.sqlite`、`var/board.html`、`var/board-data.json` 和 `var/overlay.json`。源码、`data/`、`prompts/`、`templates/`、`config.yaml` 和 `.env.example` 随仓库走。不要带 `.venv`、`.pytest_cache`、`.ruff_cache`、`var/logs`、`var/__pycache__` 和 `var/model-keys.json`。不要用目录联接指回旧位置。

接收方在新副本的根目录重新建虚拟环境，再把自己的密钥放进 `var/model-keys.json`。没有密钥时阅读页和控制台仍能打开，模型调用不会发出。程序不读取 `.env`。不要在新副本里启动控制台，除非打算把登录启动改指向新副本。当前机器的启动命令仍指向旧目录，直到有人在新副本里打开控制台。

## 禁止

- 不添加 ScrapeGraphAI，也不在代码里为它留导入或配置开关。
- 不把老项目的目录和补丁原样复制进来。
- 不把密钥写入仓库。
