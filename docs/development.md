# 开发与维护

本文只说明怎样在本仓库里工作。需求见 `prd.md`，实现见 `design.md`。

## 先启动

在仓库根目录开两个终端。当前目录必须是这个仓库，控制台从这里读 `config.yaml`，阅读页也从这里找 `var/board.html`。端口上已经有进程时不要再开一个，直接打开下面的地址。

阅读页是静态文件，没有自己的网站进程：

```powershell
.\.venv\Scripts\python -m http.server 8765
```

浏览器打开 http://127.0.0.1:8765/var/board.html 。`var/board.html` 还不存在时，这一页是 404，先在控制台抓一次，或执行一次 `poll`，文件写出后再刷新。

控制台：

```powershell
.\.venv\Scripts\python -m news_board admin
```

浏览器打开 http://127.0.0.1:8766 。终端里会打印「控制台已启动」。这个进程同时负责到点抓取。关掉浏览器不停，关掉这个终端才停。端口被占用时退出码 2，说明已经有一个控制台在跑。

两个进程互不影响。改 `templates/board.html` 之后，阅读页要等看板重新写出才变样，只刷新 8765 看不到新模板。改 `templates/admin.html` 之后，要重启控制台才变样。

`.\.venv\Scripts\python -m news_board poll` 是手动抓一轮，不是启动命令。任务开着模型时会消耗额度。平时用控制台里的「立即抓取」。

虚拟环境还没有时，先做下面的安装。

## 环境

需要 Python 3.11 或更高版本。在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

日常检查：

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check .
```

虚拟环境和 `var/` 不提交。照 `.env.example` 在终端或计划任务里设置密钥。程序不读取 `.env`。源、路径和上限在 `config.yaml`，说明见 `docs/config.md`。不要把密钥写进配置、代码、测试样本或生成的 HTML。

## 目录

```
src/news_board/     程序。poll 编排，http 是唯一网络访问
tests/              测试
config.yaml         源和运行参数
prompts/            出厂提示词。轮询使用 translate、brief、score 三段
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

`poll` 调用其余模块。这些模块之间不互相调用。

## 改动时改哪份文档

| 你改了什么 | 同时改 |
|---|---|
| 读者能看到的范围、验收、明确不做的事 | `docs/prd.md` |
| 链路、失败时怎样继续、目录职责 | `docs/design.md` |
| 表、字段、去重 | `docs/db.md` |
| 路径、上限、模型名单、源清单 | `config.yaml`，字段说明只改 `docs/config.md` |
| 评分、翻译、要点用词 | `prompts/` 下对应文件是出厂稿。控制台改动写在目标任务上 |
| 命令退出码、报文形状、JSON 字段 | `docs/api.md` |
| 版面、筛选、地图、列表 | `docs/ui.md` |
| 实现顺序 | `docs/plans/` 新增或更新对应计划，不把顺序写进需求 |
| 测试范围、用例、某一次结果 | `docs/test/` 中对应文件。新报告不改旧结论 |
| 一项不再讨论的技术取舍 | `docs/adr/` 新增一条 |
| 安装、测试或仓库约定 | 本文 |
| 以上任何一项 | `DEVLOG.md` 顶部加一条，第一行写 UTC 时间 |

README 只在入口链接或命令变化时修改。

## 禁止

- 不添加 ScrapeGraphAI，也不在代码里为它留导入或配置开关。
- 不把老项目的目录和补丁原样复制进来。
- 不把密钥写入仓库。
