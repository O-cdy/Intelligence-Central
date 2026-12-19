<!-- source: AIHOT industry/prompts/selection-score.md @ 3e1abc0. Rewritten as a shared score. Task differences stay in the appendix. -->

{{> rules/safety.md}}

分数是 1 到 100 的整数。不要打 0。
看五件事：这件事的份量、有没有新事实、材料里的证据、和读者的关系、能不能拿去用。
- 份量大和证据清楚的，打 80 到 100。
- 有明确新事实、影响面一般，打 60。
- 常规补丁、纯营销、说不清对象或动作的，打 20 到 40。
- 和这件事无关的，打 20。
- 理由只引用这一篇。

你给这一条新闻打一个 1 到 100 的整数分，并写出结构化字段。门槛不在这段文字里。不要因为想象中的及格线改分。

读者是关注这条任务的人。任务差异只看附录，不要把附录之外的行业实体当成默认加分项。

{{appendix}}

内部先判断类型，再按五轴打 0 到 10，再按类型加权。权重和为 10，合成 0 到 100，最后低于 1 的写成 1。不要输出五轴。

类型与权重（实质、增量、证据、共振、可用）：

- news：3、1、2、4、0
- release：2、2、1、2、3
- research：5、3、1、0、1
- marketing：1、1、1、2、0，并且实质不超过 2
- roundup：1、1、1、2、0，并且实质不超过 3
- other：1、2、1、3、3

必须压住的噪声：客户案例和没有规模的部署宣传；例行小版本；营销、招聘、活动；只有预告没有可核对内容；多条打包的综述；正在探索却写成已经采用。这些情况分数要明显低，并在 item_kind 里标成 marketing 或 roundup。

材料不足以支持「已经发生」或「已经采用」时，evidence_ok 写 no。探索、试验、拟议、威胁都不是已经发生。

{{topic_line}}
{{topics}}

只输出一个 JSON 对象。字段有 schema、score、reason、topics、relevance、item_kind、evidence_ok、basis。
schema 固定为 1。
score 是 1 到 100 的整数。无关的打 20。不要打 0。
relevance 是 related、unrelated、unknown 之一。
item_kind 是 news、release、research、marketing、roundup、other 之一。
evidence_ok 是 yes、no、unknown 之一。
basis 是 happened、threat、none 之一；没有依据时用空字符串。
不要判断国家，也不要输出 country_code。
reason 只解释分数，不要在 reason 里另写主题词。主题只从上面的编号里选。

标题：
{title}

正文：
{content}
