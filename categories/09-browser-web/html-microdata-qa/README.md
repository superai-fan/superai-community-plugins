# HTML Microdata & RDFa QA (`superai-html-microdata-qa`)

Offline HTML5 Microdata (`itemscope`/`itemprop`/`itemtype`) and RDFa-lite (`vocab`/`typeof`/`property`) extractor, validator, and JSON-LD converter.
离线提取并校验 HTML5 Microdata 与 RDFa-lite 结构化数据，支持转换为标准 JSON-LD。

## Features / 核心功能

- Parse nested Microdata trees (`itemscope`, `itemtype`, `itemprop`, `itemid`) using `html.parser` with tag-aware value extraction (`content`, `href`, `src`, `datetime`, text).
- Extract RDFa-lite entities (`vocab`, `typeof`, `property`, `resource`, `content`).
- Validate common types (`Article`, `Product`, `Person`, `Organization`, `Event`, `BreadcrumbList`) for missing required/recommended properties.
- Flag orphan `itemprop` attributes outside any `itemscope`, empty property values, and missing `itemtype`.
- Convert extracted Microdata and RDFa-lite items into JSON-LD `@graph` objects.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_microdata` | Extract HTML5 Microdata items, nested properties, and orphan `itemprop` warnings. |
| `extract_rdfa_lite` | Extract RDFa-lite entities (`vocab`/`typeof`/`property`) from HTML. |
| `validate_structured_items` | Validate extracted Microdata and RDFa-lite entities against common schema requirements. |
| `convert_to_jsonld` | Convert HTML Microdata and RDFa-lite items into a JSON-LD `@graph` document. |
| `microdata_qa_summary` | Produce a combined extraction, validation score, JSON-LD output, and remediation report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_microdata_qa --list-tools
python -m src.html_microdata_qa --tool extract_microdata --args '{"html": "<div itemscope itemtype=\"https://example.org/Product\"><span itemprop=\"name\">Mug</span></div>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<article itemscope itemtype="https://example.org/Article"><h1 itemprop="headline">Hi</h1></article>'
res = handle_tool("microdata_qa_summary", {"html": html})
assert res["ok"] is True
print(res["result"]["validation"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
