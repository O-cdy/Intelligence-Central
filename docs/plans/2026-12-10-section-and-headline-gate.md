# 栏目页与标题检索门 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 栏目页不再成为新闻卡；Mining & Resources 上，检索词只出现在报社或站点名字里的稿不再进入阅读结果。公司名写在标题里的真报道留下。

**Architecture:** 判断放在不读库的 `screen.py`。入库前跳过，阅读结果在 `list_board_records` 再滤一次，地图和列表一起拿掉。已在库里的行不删。标题门先只对 `wm_mining_and_resources` 打开。其他按词搜索的源用同一函数，但要等预览名单点头后再把源编号加进去。`site:` 源不进这道门。不改检索式，不做归并，不建事件表。

**Tech Stack:** Python、SQLite、pytest、现有 `poll.py` / `store/schema.py`。不提交，除非用户明确要求。

---

## 已经对齐的口径

- 整库不收：不入库；已经在库里的不再出现在看板上。不删除行。
- 栏目页：互动图表、公司概况、期权链、最新新闻稿列表。标题里点了一只代码，或标题本身就是栏目名。全库适用。
- 标题门：去掉末尾 ` - 来源` 之后，标题里要出现检索式中的至少一个词。带引号的短语整段算一个词。`site:` 和 `when:` 不算词。`oil price` 这种不带引号的写法拆成 oil、price，出现一个即可，不要求两个同时出现。
- 公司名留在标题里的真报道留下。例如 `Talamore Mining announces a lithium discovery` 含有 mining，留下。以后要追某只股票，新建一条搜索源，检索式写成公司名或代码，再把该源编号加进标题门名单。不把公司名做成禁词，也不为股票任务放行栏目页。
- 这一步接受的代价：标题只有 mine、gold、copper、nickel，没有 lithium、rare earth、cobalt、mining 的稿会被拿掉。近窗 120 条里有 46 条，名单在 `docs/plans/2026-12-10-headline-gate-preview.md`。其中包含 Ivanhoe 铜矿和 Barrick 矿场袭击。阅读页在这份名单被看过之前不要重写。

## 不在这一步做

- 不改 `data/source-feeds.yaml` 里的 mining 检索式。
- 不启用 Oil & Gas、Nuclear Energy、Pipelines & Chokepoints、Energy Crisis & Shortages。预览人数：36/146、20/107、11/146、23/139。
- 路透能源是 `site:reuters.com` 加主题词，不进标题门。
- 不做同事件归并，不建大事记。

## 已在工作区、不要推倒重写

- `src/news_board/screen.py` 的 `is_section_page`
- `src/news_board/poll.py` 入库前跳过栏目页
- `src/news_board/store/schema.py` 的 `list_board_records` 不返回栏目页
- `tests/test_screen.py` 的栏目页测试
- `docs/adr/0013-section-pages-are-not-news.md`、`docs/prd.md`、`docs/design.md`、`docs/test/tc.md` 里已经写上的栏目页句子

`poll.py` 的 import 顺序还没过 ruff，补标题门时一并整理。

---

### Task 1: 标题门的纯函数

**Files:**
- Modify: `src/news_board/screen.py`
- Test: `tests/test_screen.py`

**Step 1: 写失败测试**

覆盖这些例子：

```python
MINING = "https://news.google.com/rss/search?q=(lithium+OR+%22rare+earth%22+OR+cobalt+OR+mining)+when:3d"

def test_publisher_name_alone_does_not_count():
    title = "MLB, players set to resume talks today - The Mining Journal"
    assert headline_has_query_term(title, MINING) is False

def test_company_name_in_the_headline_stays():
    title = "Talamore Mining announces a lithium discovery - Reuters"
    assert headline_has_query_term(title, MINING) is True

def test_a_mine_story_without_the_query_word_drops():
    title = "Ivanhoe Mines eyes partners for second Congo copper mine - Mining.com"
    assert headline_has_query_term(title, MINING) is False

def test_unquoted_words_match_one_at_a_time():
    oil = "https://news.google.com/rss/search?q=(oil+price+OR+OPEC+OR+%22natural+gas%22)+when:2d"
    assert headline_has_query_term("U.S. Oil Inventories Climb - OilPrice.com", oil) is True
    assert headline_has_query_term("Molten salt storage at a coal plant - OilPrice.com", oil) is False

def test_site_restriction_is_not_a_term():
    url = "https://news.google.com/rss/search?q=site:reuters.com+world"
    assert feed_uses_headline_gate(url) is False
```

**Step 2: 跑测试，确认新名字还不存在**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_screen.py -q`

Expected: FAIL，`headline_has_query_term` 未定义。

**Step 3: 实现**

`query_terms(url) -> list[str]`：只解析 Google News 搜索地址的 `q`。去掉 `when:` 和 `site:`。按 `OR` 拆开后，引号短语保留，其余按空白拆成词，大小写不敏感。没有内容词时返回空列表。

`feed_uses_headline_gate(url) -> bool`：是 `news.google.com` 的搜索地址，且 `query_terms` 非空。纯 `site:` 地址返回 False。

`headline_has_query_term(title, url) -> bool`：地址不使用标题门时返回 True。否则去掉标题最后一个 ` - ` 之后的来源名，任一检索词出现在剩余标题里则 True。

**Step 4: 再跑测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_screen.py -q`

Expected: PASS。

---

### Task 2: 只对矿业源使用标题门

**Files:**
- Modify: `src/news_board/screen.py`
- Modify: `src/news_board/poll.py`（`_store_feed_items`，约 1084 行）
- Modify: `src/news_board/store/schema.py`（`list_board_records` 的 SELECT 与过滤）
- Test: `tests/test_screen.py`

**Step 1: 写失败测试**

常量只有 `wm_mining_and_resources`。

- 矿业源上的 MLB 标题不入库，日志含 `headline skip`。
- 同一函数下，油气源的「标题里没有 oil」的稿仍然入库。
- 已经在库里的 MLB 行，`list_board_records` 不返回；同一库里的锂矿稿照常返回。
- `Talamore Mining (TALMF) Interactive Stock Chart` 仍由栏目页规则挡住，即使标题里有 mining。

入库测试沿用 `tests/test_screen.py` 里现有的 `_store_feed_items` 写法。阅读结果测试需要 SELECT 带上 `feeds.url`，过滤时把源编号和地址一起交给 `screen`。

**Step 2: 跑新测试，确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_screen.py -q`

Expected: FAIL。

**Step 3: 接上调用**

`screen.HEADLINE_GATE_FEEDS = frozenset({"wm_mining_and_resources"})`。

`accepts_headline(feed_id, title, url)`：源编号不在名单里，返回 True。在名单里且 `feed_uses_headline_gate(url)` 时，返回 `headline_has_query_term`。

`_store_feed_items` 在栏目页判断之后调用。跳过时写 `headline skip`，并另记 `headline skipped N`。整理 `poll.py` 的 import，让 ruff 通过。

`list_board_records` 的 SELECT 增加 `feeds.url AS feed_url`。栏目页照旧跳过。`accepts_headline` 为 False 的也跳过。

**Step 4: 跑测试和 ruff**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_screen.py tests/test_score_scale.py -q`

Run: `.\.venv\Scripts\python.exe -m ruff check src/news_board/screen.py src/news_board/poll.py src/news_board/store/schema.py tests/test_screen.py`

Expected: PASS，ruff 无输出。

---

### Task 3: 文档

**Files:**
- Create: `docs/adr/0014-headline-must-carry-the-query.md`
- Modify: `docs/adr/README.md`
- Modify: `docs/prd.md`（目标第 4 条已有栏目页句子，补上标题门只先用于矿业源）
- Modify: `docs/design.md`（任务模块那段已有栏目页句子，补上同一处）
- Modify: `docs/test/tc.md`
- Modify: `DEVLOG.md`（第一行用当时的 UTC 时间）

ADR 0014 写明：决定、理由、46 条里包含真矿业稿这一代价、其他源和 `site:` 源不启用、公司追踪靠新检索式而不是禁公司名。不改 ADR 0013 的正文。

用例：

- TC-SCREEN-03：矿业源上，检索词只在来源名里的稿不入库。
- TC-SCREEN-04：标题含公司名和 mining 的稿入库。标题只有 copper mine、没有这四个词的稿不入库。
- TC-SCREEN-05：油气源即使标题没有检索词，这一步仍入库。

不提交。

---

### Task 4: 阅读页先不要按这 46 条重写

栏目页的代码已经会从 `list_board_records` 拿掉图表、概况、期权链。标题门的代码接上之后，下一次写看板会同时拿掉预览里的 46 条。

在用户看过 `docs/plans/2026-12-10-headline-gate-preview.md` 的矿业源一节之前，不要运行写看板，也不要为了验证去跑全量 `poll`。

用户确认之后，用现有库重写 `var/board.html` 和 `var/board-data.json`，不重新抓取。然后打开阅读页，确认 TALMF 的图表、概况、期权链和 MLB 卡片不在，标题里带 lithium、rare earth、cobalt 或 mining 的稿还在。

---

### Task 5: 其他源以后再开

预览已经写在 `docs/plans/2026-12-10-headline-gate-preview.md`。要启用某一条时，只把源编号加进 `HEADLINE_GATE_FEEDS`，并先改 `prd.md`。不要在这一步加。
