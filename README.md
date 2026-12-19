# Intelligence Central

内部使用。当前通路是 RSS、NewAPI、SQLite 和一份静态阅读页。目标和模块见 [docs/prd.md](docs/prd.md)。

评分标准与提示词包借鉴 AIHOT（© 数字生命卡兹克，MIT；AIHOT 名称与 Logo 除外）。

日常启动在仓库根目录，两个终端各跑一条。端口已经有进程就不要再开，直接打开地址。没有单独的前端工程，也不用构建。Windows 用 PowerShell；macOS / Linux 把命令里的 `.\.venv\Scripts\python` 换成 `.venv/bin/python`，其余相同。

阅读页：

```powershell
.\.venv\Scripts\python -m news_board serve
```

打开 http://127.0.0.1:8765/var/board.html

产品根的 `product.json` 登记这条阅读页，`entry` 是 `var/board.html`。从底座打开壳见 [docs/playbooks/open-shell.md](../../docs/playbooks/open-shell.md)。

控制台：

```powershell
.\.venv\Scripts\python -m news_board admin
```

打开 http://127.0.0.1:8766

阅读页只看已经写出的看板。控制台改配置，并负责到点抓取。第一次安装、改模板之后怎样才能在页面上看到，见 [docs/development.md](docs/development.md) 的「先启动」。

| 文档 | 内容 |
|---|---|
| [docs/config.md](docs/config.md) | 配置 |
| [docs/prd.md](docs/prd.md) | 需求与验收 |
| [docs/design.md](docs/design.md) | 链路 |
| [docs/db.md](docs/db.md) | 数据库 |
| [docs/api.md](docs/api.md) | 命令与报文 |
| [docs/ui.md](docs/ui.md) | 界面 |
| [docs/test](docs/test/README.md) | 测试计划、用例、报告 |
| [docs/adr](docs/adr/README.md) | 已定取舍 |
| [docs/development.md](docs/development.md) | 安装与维护 |
| [CONSTITUTION.md](CONSTITUTION.md) | 不可违背的规则 |
| [DEVLOG.md](DEVLOG.md) | 变更记录 |

安装、启动和测试见 [docs/development.md](docs/development.md)。

出厂默认在 `config.yaml`。本机改过的源、定时计划和模型订阅在 overlay。目标任务和标签指标在 SQLite。定时任务只决定何时抓。界面上的「任务」是代码里的 `goal`。译文和分数怎么分开，见 [docs/design.md](docs/design.md)。模型默认关。
