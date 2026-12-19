# 决策记录

已采纳的取舍写在这里。每条记录保持原样，改变决定时新增一条，不改写旧条目的结论。

| 编号 | 标题 |
|---|---|
| [0001](0001-sqlite-static-board.md) | SQLite 保存事实，导出静态 HTML |
| [0002](0002-exclude-scrapegraphai.md) | 不纳入 ScrapeGraphAI |
| [0003](0003-news-center.md) | 全球新闻中心，一种新闻记录，多种读法 |
| [0004](0004-goals-and-vocabularies.md) | 两条词表，解读按目标任务分开 |
| [0005](0005-task-module.md) | 任务模块含定时任务与目标任务，标签指标在控制台维护 |
| [0006](0006-shared-translation.md) | 译文一条新闻一份，分数留在目标任务 |
| [0007](0007-guangchu-gate-and-score-scale.md) | 光储新稿设入库门，分数同一次改为百分制 |
| [0008](0008-dual-pane-and-hotplug.md) | 阅读页双形态由组件注册组装，流水线步骤可插拔 |
| [0009](0009-default-layout-and-saved-adaptive.md) | 默认布局：新闻为主 + 左栏地理情境合卡；取代旧三卡默认；已保存不迁移 |
| [0010](0010-wide-display-ignores-saved-layout.md) | 宽屏「全球分布」展示不因已保存布局改用保存像素；取代 0009 的该条展示规则，存储仍不迁移 |
| [0011](0011-edit-confirmed-layout-stays-on-wide-display.md) | 宽屏「全球分布」展示保留编辑确认过的布局；取代 0010「后果」中「完成编辑后回到已确认构图」，旧保存记录仍不改变宽屏展示 |
| [0012](0012-shared-text-before-score.md) | 共用文字是评分之后的一次请求；不占每源 3 个评分稿位；这一版不打开导语页 |
| [0013](0013-section-pages-are-not-news.md) | 行情站点的常设栏目页不是新闻；不归并，也不做事件时间链 |
| [0014](0014-body-before-score.md) | 评分前为打开开关的源补正文；没有材料的新稿不打分 |
| [0015](0015-google-news-article-url.md) | 谷歌新闻文章链接先换成出版方地址，壳页不写入正文 |
| [0016](0016-top-split-skeleton.md) | 宽屏默认骨架改成顶栏和左右分栏；旧确认记录要有 top-split 标记才覆盖这一骨架 |
| [0017](0017-platform-rail.md) | 平台窄侧栏是看板入口；只有 platform-rail 标记才套用保存的列宽，top-split 不再覆盖 |
| [0018](0018-kpi-display-height.md) | KPI 区显示高度不超过内容；确认过的位置、列宽、地图、排行和列表尺寸仍保留，存储键不升 |
| [0019](0019-display-fills-viewport.md) | 确认布局矮于视口时只在显示时拉满一屏；补充 0011 和 0018，存储键不升 |
| [0020](0020-news-chain-and-reservations.md) | 评分改提示词包和结构化字段；材料门替代短语表；事件、热点、日报、读者只留契约 |
| [0021](0021-drop-soft-title-shortcut.md) | 不再用软标题短语跳过评分；取代 0020 里保留 `_SOFT_TITLE` 的那一句，旧结论不改写 |
| [0022](0022-wide-locks-narrow-scrolls.md) | 大屏阅读页锁在一屏；窄屏允许纵向滚动。0009 的短滚和后来的窄屏不滚动都不再是现行规则 |

0004 和 0005 正文里的「标签」是写下时的用词。现行说法是主题，字段和阅读页以 0007 之后的库为准，旧条目不改写。
