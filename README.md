# News Central

内部使用的全球新闻中心。当前通路是 RSS、NewAPI、SQLite 和一份静态阅读页。目标和模块见 [docs/prd.md](docs/prd.md)。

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
| [docs/plans/2026-11-09-phase1.md](docs/plans/2026-11-09-phase1.md) | 第一阶段实现顺序 |
| [docs/development.md](docs/development.md) | 安装与维护 |
| [CONSTITUTION.md](CONSTITUTION.md) | 不可违背的规则 |
| [DEVLOG.md](DEVLOG.md) | 变更记录 |

安装和测试见 [docs/development.md](docs/development.md)。

出厂默认在 `config.yaml`。本机改过的源、定时计划和模型订阅在 overlay。目标任务和标签指标在 SQLite。定时任务只决定何时抓。界面上的「任务」是代码里的 `goal`，决定怎么解读。国家由标题规则写入 `analyses`。译文、分数和标签以 `goal_readings` 为准。模型默认关。
