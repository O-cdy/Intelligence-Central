# 新稿评分抽检表

2026-12-10 清库后的第 49 次轮询。新稿全部是 `text_cohort = 1`。材料不足的稿没有成功分，不进均分。临界带的第二票没有打开。

抽了 28 条。有正文 15 条，导语级 6 条，只有标题 7 条。专名对错记在文末。评分表只收这 28 条里已经打过分、或明确不该有分的稿。

| 材料摘录 | 任务 | 期望分数段 | 期望主题 | 实际分数 | 实际主题 | 理由是否回到材料 |
|---|---|---|---|---|---|---|
| Introducing Gemini 4 Neon。新模型，正文在。 | AI 行业新闻 | 80–100 | ai_llm、ai_product | 80 | ai、ai_compute、ai_llm、ai_product、ai_reason、ai_serving、ai_training | 是。主题比理由宽，理由没写安全和训练 |
| Introducing Gemini 4 Live 与 Live Translate。正文在。 | AI 行业新闻 | 80–100 | ai_llm、ai_product | 80 | ai、ai_compute、ai_llm、ai_product、ai_reason、ai_serving | 是 |
| 用智能体和形式化验证加快量子算法。正文在。 | AI 行业新闻 | 60–80 | ai_research | 80 | ai、ai_compute、ai_llm、ai_reason、ai_research、ai_safety、ai_training | 是。80 停在新模型带的上沿 |
| CUGA 能自己听、做、再汇报。正文在。 | AI 行业新闻 | 60–80 | ai_agent、ai_product | 80 | ai、ai_agent、ai_compute、ai_product、ai_serving | 是 |
| 新基准 recall-eval。正文在。 | AI 行业新闻 | 60–80 | ai_product | 80 | ai、ai_compute、ai_product、ai_reason、ai_serving、ai_training | 是 |
| Copilot Fusion，编码智能体、成本降到三分之一。订阅全文。 | AI 行业新闻 | 80–100 | ai_coding、ai_product | 80 | ai、ai_agent、ai_coding、ai_microsoft、ai_product | 是 |
| 私人漏洞报告在 GitHub 上的增长。订阅全文。 | AI 行业新闻 | 40–60 | ai_safety | 60 | ai、ai_industry、ai_research、ai_safety | 是。理由写了影响面一般 |
| 亚马逊再次在得州试送货机器人。订阅全文。 | AI 行业新闻 | 20–40 | ai_robot | 40 | ai、ai_product、ai_robot | 是。理由写成常规更新 |
| Gemini 商业智能体全球推出，并发布 Minis。只有导语。 | AI 行业新闻 | 80–100 | ai_product、ai_llm | 90 | ai、ai_agent、ai_gemini、ai_llm、ai_product | 是 |
| FrontierCS 2，删掉论文贡献再让模型重做。只有导语。 | AI 行业新闻 | 60–80 | ai_benchmark、ai_research | 80 | ai、ai_benchmark、ai_product、ai_research | 是 |
| 机器人用刀削皮。只有导语。要点里「削皮」写成了「剥削」，理由没有跟着写错。 | AI 行业新闻 | 60–80 | ai_robot | 80 | ai、ai_compute、ai_reason、ai_robot、ai_training | 是 |
| K-Search 把 CUDA 内核经验迁到 Apple Silicon。只有导语。 | AI 行业新闻 | 60–80 | ai_compute | 80 | ai、ai_compute、ai_research、ai_safety、ai_serving、ai_training | 是 |
| ChatGPT 文本水印 textGrain 不适合日常检测。只有导语。 | AI 行业新闻 | 40–60 | ai_llm | 60 | ai、ai_chatgpt、ai_llm | 是 |
| 飓风 Melissa 一年后的回顾。正文写多米尼加等地停电。 | 储能 | 不超过 40 | extreme_weather、outage | 80 | extreme_weather、outage | 部分。正文有 Power outages，理由写成牙买加大面积停电，并先贴了评分规则。主题和这句话一致，分数偏高 |
| 节日公路可能遇冬季风暴和延误。正文没有停电。 | 储能 | 不超过 40 | extreme_weather | 40 | extreme_weather、outage | 否。理由写没有停电，主题仍有 outage |
| 普京年度记者会。 | 储能 | 20 | 无 | 20 | outage | 否。理由写未提及停电，主题却是 outage |
| 加沙风暴致流离者死亡。摘要是风雨致死，没有电网。 | 储能 | 不超过 40 | extreme_weather | 80 | extreme_weather、outage | 否。理由只有评分规则那一句，没有回到这篇 |
| MedGemma 2，开放医疗模型。无正文、无合格导语。 | AI 行业新闻 | 不打分，标题明确相关，按原计划应留下待补 | 无 | 无，thin / material | 无 | 无理由 |
| transformer 残差连接。无正文、无合格导语。 | AI 行业新闻 | 同上 | 无 | 无，thin / material | 无 | 无理由 |
| 更好的工作是否意味着更好的员工。标题看不出是不是人工智能。 | AI 行业新闻 | 不打分 | 无 | 无，thin / material | 无 | 无理由 |

理由里出现「停电」「blackout」或「电网中断」的成功分共 4 条，主题里都有 `outage`。其中 3 条和理由矛盾：节日公路和普京稿是在否定停电，加沙稿只复述了规则。牙买加那条主题和理由同向，但理由把材料说大了。缺 `outage` 的条数是 0。这是规则按词匹配，否定句也会带上主题。

## 专名

同一批 28 条。模型名留原文算对。译成普通名词算错。

| 档 | 原文专名 | 中文写法 | 对错 |
|---|---|---|---|
| 正文 | Gemini 4 Hydrogen | Gemini 4 Hydrogen | 对 |
| 正文 | Gemini 4 Argon | Gemini 4 Argon | 对 |
| 正文 | Gemini Omni 1.2 Flash | Gemini Omni 1.2 Flash | 对 |
| 正文 | Gemini 4 Neon | Gemini 4 Neon | 对 |
| 正文 | Gemini 4 Carbon | Gemini 4 Carbon | 对 |
| 正文 | Rumble-2-Flash | Rumble-2-Flash | 对 |
| 正文 | Nano Banana 3 | Nano Banana 3 | 对 |
| 正文 | SynthID Bio | SynthID Bio | 对 |
| 正文 | Qwen 4 | Qwen 4 | 对 |
| 正文 | Mistral Large 4 | Mistral Large 4 | 对 |
| 正文 | Le Chonk | Le Chonk | 对 |
| 正文 | Live Avatar | 实时头像 | 错 |
| 正文 | Harness Adapters | 适配器 | 错 |
| 正文 | Search Toolkit | 搜索工具包 | 错 |
| 正文 | open-weight | 开放重量级 | 错 |
| 导语 | FrontierCS 2 | FrontierCS 2 | 对 |
| 导语 | Minis | Minis | 对 |
| 导语 | textGrain | textGrain | 对 |
| 导语 | Claude | Claude | 对 |
| 导语 | Earthborne Rangers | 地球探险者 | 错 |
| 导语 | K-Search | K-搜索 | 错 |
| 标题 | MedGemma 2 | MedGemma 2 | 对 |
| 标题 | ToolGrad | ToolGrad | 对 |
| 标题 | Diffusion Controller | Diffusion Controller | 对 |
| 标题 | GLM-5.4 | GLM-5.4 | 对 |
| 标题 | Voxtral | Voxtral | 对 |
| 标题 | transformer | 变压器 | 错 |
| 标题 | Open ASR Leaderboard | Open ASR 领导板 | 错 |

错 8 条。Flash、Hydrogen、Argon、Neon、Carbon 这轮都留了原文，没有再译成闪光灯、氢能源或氩气。
