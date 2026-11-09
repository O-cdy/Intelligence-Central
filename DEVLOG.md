2026-11-09T03:50:32Z

## 变更
- 把说明拆成需求、实现、决策记录和开发维护四份，宪法改为只规定各写一处。
- 写下 PRD、两条架构决策和开发说明。ScrapeGraphAI 明确不进入依赖、接口和实现。
- 立起可安装的 Python 包：`pyproject.toml`、`src/news_board`、测试与 Ruff。抓取命令仍未实现。

## 验证
- `pip install -e ".[dev]"` 成功。
- `pytest` 2 项通过，其中一项确认依赖清单不含 ScrapeGraphAI。
- `ruff check .` 通过。

---

2026-11-09T03:32:29Z

## 变更
- 新建独立项目目录 `news_board`，与 `disaster_news_scraper` 分开。
- 写下项目宪法、唯一设计文档和本日志。
- 确定第一阶段只做主题 RSS、一次 NewAPI 解析和静态 HTML 看板。尚未写抓取代码。

## 验证
- 文档互链可读。设计细节只出现在 `docs/design.md`。
