# Glossary Extract / 双语领域术语提取器

Pure Python 3.12 stdlib bilingual EN/ZH domain-term and acronym extractor for multi-document transcripts. Ranks candidate terms with PMI, C-value, and TF-IDF, pairs inline definitions, and renders clean Markdown/JSON glossary drafts.

纯 Python 3.12 标准库实现的多文档双语领域术语与缩略词提取插件。基于 PMI、C-value 与 TF-IDF 综合评分，自动配对上下文释义并生成术语表草案。

## Features / 功能特性

- **Acronym Extraction & Expansion / 缩略词与展开配对**: Finds uppercase acronyms and pairs inline expansions such as `Service Level Objective (SLO)` or `SLO (Service Level Objective)`.
- **PMI & C-Value Multi-Word Scoring / 词组 PMI 与 C-value 评分**: Identifies recurring bilingual noun phrases and technical bigrams/trigrams while down-weighting nested fragments.
- **Multi-Doc TF-IDF Ranking / 多文档 TF-IDF 排序**: Highlights terms distinctive across documents instead of generic filler.
- **Definition Pairing / 释义句子匹配**: Pairs candidate definitions using bilingual cue patterns (`is`, `means`, `refers to`, `是指`, `指的是`).
- **Glossary Draft Output / 术语表草案输出**: Exports structured Markdown tables or JSON drafts.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_acronyms` | Extract acronyms and inline expansions / 提取缩略词与括号展开 |
| `score_term_candidates` | Score EN/ZH terms via PMI, C-value, and TF-IDF / 基于 PMI/C-value/TF-IDF 评分 |
| `pair_definitions` | Pair candidate terms with definition sentences / 为候选术语匹配定义句 |
| `build_glossary_draft` | Combine terms, acronyms, and definitions / 生成完整术语表草案 |
| `render_glossary_report` | Render Markdown table or JSON draft / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.glossary_extract --list-tools
python -m src.glossary_extract --tool extract_acronyms --args '{"documents":["We track Service Level Objective (SLO) and error budget."]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "build_glossary_draft",
    {"documents": ["Service Level Objective (SLO) is a reliability target.", "Our SLO target guides error budget alerts."]},
)
print(out["result"]["acronyms"], out["result"]["terms"][:3])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
