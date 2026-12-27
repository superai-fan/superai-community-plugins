# Conversation Readability Level / 双语会话可读性与认知负荷分析器

Pure-Python 3.12 stdlib bilingual EN/ZH readability, cognitive-load, jargon/acronym density analyzer, and plain-language rewrite helper.
纯 Python 3.12 标准库中英文会话可读性、认知负荷、术语缩写密度评估及平实改写建议插件。

- Homepage: <https://superai.fan/plugins/conv-read-level>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Readability Metrics**: Computes EN Flesch Reading Ease & Grade Level alongside ZH character-per-sentence and clause-load scores.
  **双语可读性指标**：同时支持英文 Flesch 易读分与等级以及中文句均字数与分句负荷。
- **Passive, Jargon & Acronym Density**: Quantifies passive-voice constructions, corporate/tech jargon hits, and undefined acronym density per 100 units.
  **被动、黑话与缩写密度**：量化被动语态、行话术语与未定义缩写的出现频率。
- **Cognitive-Load Scoring**: Combines sentence length, clause nesting, jargon, passive voice, and acronyms into a `low`/`medium`/`high` load rating.
  **认知负荷评级**：综合句法复杂度与术语负担划分低/中/高认知负荷等级。
- **Plain-Language Suggestions & Rewrites**: Suggests simpler EN/ZH substitutions and compares before/after readability deltas.
  **平实改写与对比**：输出更通俗的替换建议并对比改写前后得分变化。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_readability` | Measure sentence/clause length, reading grade, passive, jargon, acronym, and cognitive load. |
| `suggest_plain_rewrites` | Return plain-language substitutions and a simplified preview draft. |
| `compare_turn_readability` | Compare readability scores across multiple conversation turns or before/after edits. |
| `flag_dense_sentences` | Pinpoint sentences exceeding length or clause-complexity thresholds. |
| `render_readability_report` | Render an analysis result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.conv_read_level --list-tools
python -m src.conv_read_level --tool analyze_readability --args '{"text": "We must utilize the API to leverage synergy and optimize KPIs."}'
```

## Python API Example / Python 调用示例

```python
from src.conv_read_level import handle_tool

out = handle_tool(
    "suggest_plain_rewrites",
    {"text": "In order to commence deployment, please utilize the updated guide."},
)
print(out["ok"], out["result"]["rewritten"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
