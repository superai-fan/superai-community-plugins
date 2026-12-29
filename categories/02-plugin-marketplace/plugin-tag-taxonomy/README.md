# Plugin Tag Taxonomy Auditor / 插件意图标签体系与同义词审计器

Pure-Python 3.12 stdlib normalizer, synonym-cluster analyzer, and coverage auditor for marketplace `intent_tags`.
纯 Python 3.12 标准库离线插件市场意图标签体系治理插件，支持规范化、同义词聚类、覆盖度评估与改进建议。

- Homepage: <https://superai.fan/plugins/plugin-tag-taxonomy>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tag Normalization**: Trim, lowercase ASCII, normalize separators, collapse known synonyms, deduplicate, and enforce length bounds.
  **标签规范化**：统一大小写与分隔符、映射已知同义词、去重并检查长度上限。
- **Synonym Clustering**: Group near-duplicate tags using bilingual synonym mappings and Levenshtein edit distance.
  **同义词聚类**：基于双语同义词表与编辑距离识别重复语义簇。
- **Catalog Tag Audit**: Flag under-tagged, over-tagged, duplicate-tagged, over-generic, and single-language entries.
  **目录标签体检**：定位标签不足、超量、重复、过于宽泛或缺失双语的插件。
- **Category Coverage & Improvements**: Compute per-category EN/ZH coverage stats and propose cleaner tags.
  **分类覆盖与优化建议**：统计各分类关键词覆盖并生成标签改写建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `normalize_intent_tags` | Normalize, map synonyms, deduplicate, and validate a tag list. |
| `cluster_synonym_tags` | Cluster synonym and near-duplicate tags across a plugin catalog. |
| `audit_catalog_tagging` | Flag under-tagged, over-tagged, over-generic, and single-language plugins. |
| `compute_category_coverage` | Measure tag richness and bilingual coverage per category. |
| `suggest_tag_improvements` | Recommend normalized tags and missing EN/ZH balance for one plugin. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_tag_taxonomy --list-tools
python -m src.plugin_tag_taxonomy --tool normalize_intent_tags --args '{"tags": ["Sec_Audit", "security-check", "权限审计", "plugin"]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_tag_taxonomy import handle_tool

out = handle_tool("cluster_synonym_tags", {"tags": ["lint", "linter", "security-audit", "sec-audit", "安全"]})
print(out["ok"], out["result"]["clusters"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
