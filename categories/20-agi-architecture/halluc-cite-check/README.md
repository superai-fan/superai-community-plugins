# RAG Citation Grounding & Attribution Auditor / RAG 引用溯源与幻觉核验器

`superai-halluc-cite-check` is a pure-stdlib MCP plugin for auditing inline RAG citations (`[1]`, `[doc-id]`), verifying numeric and lexical grounding, catching dangling references, and suggesting missing attributions.

本插件为纯 Python 3.12 标准库实现的 RAG 引用溯源核验引擎，支持行内引用校验、数值与词法证据对齐、悬空引用检测以及未引用断言的来源匹配建议。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `verify_citations` | Checks every sentence and its inline `[1]`/`[doc-id]` citations against source chunks, reporting supported claims, weak citations, and dangling refs. | 逐句核验行内引用与源文档片段的一致性，标记支撑充分、弱支撑、悬空引用与未引用断言。 |
| `suggest_citations` | Suggests best-matching source chunks for uncited sentences based on lexical and numeric overlap. | 为未标注引用的句子基于词法与数值重叠度推荐最匹配的来源片段。 |
| `audit_numeric_claims` | Extracts numeric values/percentages from an answer and verifies presence in cited or available sources. | 提取回答中的数字与百分比并核验其是否在已引用或可用来源片段中出现。 |
| `build_bibliography` | Renders a normalized Markdown reference list showing cited usage counts and unused source IDs. | 生成标准化的 Markdown 参考文献列表，统计各来源被引用次数与未使用项。 |

## CLI Usage / 命令行用法

```bash
python -m src.halluc_cite_check --list-tools
python -m src.halluc_cite_check --tool verify_citations --args '{"answer":"Revenue grew 15% [1].","sources":[{"id":"1","text":"Annual revenue grew 15% this year."}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
