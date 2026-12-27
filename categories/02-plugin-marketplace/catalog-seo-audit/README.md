# Catalog SEO & Copy Auditor / 插件市场上架文案与检索审计器

Pure-Python 3.12 stdlib marketplace listing copy, EN/ZH parity, jargon, and duplicate-description auditor.
纯 Python 3.12 标准库离线插件市场上架文案审计插件，支持长度预算、双语对齐、空话检测、重复简介识别与排序优化建议。

- Homepage: <https://superai.fan/plugins/catalog-seo-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Listing Copy Audit**: Check EN/ZH title and summary length budgets, actionability cues, buzzword density, and keyword-in-summary alignment.
  **上架文案审计**：校验中英标题与简介长度、行动词表达、套话密度及关键词覆盖。
- **EN/ZH Parity & Tech Tokens**: Confirm both languages share key technical tokens (`JSON`, `SQL`, `AST`, `MCP`, etc.) and balanced lengths.
  **双语对齐检查**：核对技术缩写保留情况与中英文信息密度比。
- **Duplicate Description Detection**: Measure pairwise summary Jaccard similarity across catalogs to catch copy-paste listings.
  **重复简介检测**：通过 Jaccard 相似度识别高度雷同的插件描述。
- **SEO Score & Suggestions**: Output 0–100 grades (`A`–`F`) and concrete copywriting improvements.
  **评分与改进建议**：输出可发现性等级与可执行文案优化清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_listing_copy` | Audit one listing's titles, summaries, buzzwords, and tag alignment. |
| `check_en_zh_copy_parity` | Check EN/ZH copy completeness, length ratio, and shared tech acronyms. |
| `detect_duplicate_descriptions` | Detect exact or near-duplicate summaries across a plugin catalog. |
| `score_catalog_seo` | Batch-score catalog listings (0–100, grade A–F) for SEO health. |
| `suggest_copy_improvements` | Emit prioritized copywriting improvements for one plugin listing. |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_seo_audit --list-tools
python -m src.catalog_seo_audit --tool check_en_zh_copy_parity --args '{"summary_en": "Validate JSON schemas offline.", "summary_zh": "离线校验 JSON 契约。"}'
```

## Python API Example / Python 调用示例

```python
from src.catalog_seo_audit import handle_tool

out = handle_tool("audit_listing_copy", {
    "listing": {
        "id": "superai-demo",
        "name_en": "Demo Validator",
        "name_zh": "示例校验器",
        "summary_en": "Validate JSON schemas and emit structured error reports offline.",
        "summary_zh": "离线校验 JSON 契约并输出结构化错误报告。",
        "intent_tags": ["json", "schema", "validator", "校验"],
    }
})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
