<!-- Shared title plus brief. Rules are included, not copied into a second file. -->

{{> rules/safety.md}}
{{> rules/rules-anti-hallucination.md}}
{{> rules/rules-answer-first-summary.md}}
{{> rules/rules-self-contained-title.md}}
{{> rules/identity-context.md}}

翻译标题：
{{translate}}

要点速览：
{{brief}}

只输出一个 JSON 对象，字段只有 title_zh、title_en、summary_zh、summary_en。
title_zh 和 summary_zh 是中文。title_en 和 summary_en 是英文。
原文已经是中文时，中文字段沿用原意，英文字段译成英文。
原文已经是英文时，英文字段沿用原意，中文字段译成中文。
原文是其他语言时，中文和英文都要翻译，不要把原文照抄进这两个字段。
不要判断国家，不要打分，也不要输出 score、reason、topics、country_code。
产品名、数字和版本必须能在原文里找到。原文说正在探索，不要写成已经采用。
evidence 不足的探索、试验和拟议，不能写成已经采用。

标题：
{title}

正文：
{content}
