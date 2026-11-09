# 开发与维护

本文只说明怎样在本仓库里工作。需求见 `prd.md`，实现见 `design.md`。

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

虚拟环境和 `var/` 不提交。密钥放在环境变量 `NEWSBOARD_NEWAPI_API_KEY`，需要时再设 `NEWSBOARD_NEWAPI_BASE`。不要写进代码、测试样本或生成的 HTML。

## 目录

```
src/news_board/     程序
tests/              测试
feeds.yaml          源清单，实现轮询时加入
templates/          看板模板，实现渲染时加入
var/                数据库、看板和日志
docs/prd.md         需求
docs/design.md      链路
docs/db.md          数据库
docs/api.md         命令与报文
docs/ui.md          界面
docs/test/          计划、用例、报告
docs/adr/           已定取舍
docs/development.md 本文
```

轮询入口可以调用抓取、提取、解析、存储和渲染。这五块之间不互相调用内部步骤。

## 改动时改哪份文档

| 你改了什么 | 同时改 |
|---|---|
| 读者能看到的范围、验收、明确不做的事 | `docs/prd.md` |
| 链路、失败时怎样继续、目录职责 | `docs/design.md` |
| 表、字段、去重 | `docs/db.md` |
| 命令、报文、模型 JSON | `docs/api.md` |
| 版面、分组、筛选、空状态 | `docs/ui.md` |
| 测试范围、用例、某一次结果 | `docs/test/` 中对应文件。新报告不改旧结论 |
| 一项不再讨论的技术取舍 | `docs/adr/` 新增一条 |
| 安装、测试或仓库约定 | 本文 |
| 以上任何一项 | `DEVLOG.md` 顶部加一条，第一行写 UTC 时间 |

README 只在入口链接或命令变化时修改。

## 禁止

- 不添加 ScrapeGraphAI，也不在代码里为它留导入或配置开关。
- 不把老项目的目录和补丁原样复制进来。
- 不把密钥写入仓库。
