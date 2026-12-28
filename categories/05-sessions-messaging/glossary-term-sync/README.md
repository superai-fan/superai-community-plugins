# Glossary Term Sync / 术语表一致性检查器

Pure-Python 3.12 stdlib terminology extractor, variant detector, and glossary consistency checker for conversations and docs.
纯 Python 3.12 标准库术语提取、变体检测与术语表一致性检查插件。

- Homepage: <https://superai.fan/plugins/glossary-term-sync>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Term & Acronym Extraction**: Surfaces acronyms, inline definitions (`X (Full Name)`, `X是指Y`), camelCase/snake_case/kebab-case identifiers, and repeated key terms.
  **术语与缩写提取**：自动提取缩写、行内定义、不同命名风格标识符及高频词条。
- **Variant & Alias Detection**: Clusters formatting variants (`rateLimit`, `rate_limit`, `rate-limit`, `Rate Limit`) and bilingual aliases.
  **变体与别名聚类**：识别命名风格差异及中英文别名冲突。
- **Consistency Checking**: Audits drafts or transcripts against a canonical glossary with line numbers and replacement hints.
  **一致性审查**：对照规范术语表定位不规范写法并给出替换建议。
- **Canonical Mapping & Export**: Proposes dominant canonical forms and exports Markdown, CSV, or JSON glossary tables.
  **规范映射与导出**：推荐标准词条并导出 Markdown、CSV 或 JSON 术语表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_glossary_terms` | Extract acronyms, inline definitions, and technical terms with counts. |
| `detect_term_variants` | Detect formatting/casing/separator and bilingual alias variants across texts. |
| `check_terminology_consistency` | Audit text against canonical terms and disallowed variants. |
| `suggest_canonical_map` | Recommend canonical mappings based on frequency dominance. |
| `export_glossary_table` | Export glossary entries as Markdown, CSV, or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.glossary_term_sync --list-tools
python -m src.glossary_term_sync --tool detect_term_variants --args '{"texts": ["Set rateLimit=10 and rate_limit=20"]}'
```

## Python API Example / Python 调用示例

```python
from src.glossary_term_sync import handle_tool

out = handle_tool(
    "check_terminology_consistency",
    {
        "text": "Use rate_limit headers instead of rate-limit config.",
        "canonical_glossary": {"rateLimit": ["rate_limit", "rate-limit"]},
    },
)
print(out["ok"], out["result"]["consistency_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
