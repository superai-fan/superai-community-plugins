# Multi-Registry Hub / 多源插件索引聚合中心

**ID:** `superai-multi-registry-hub`  
**Category:** 插件市场与管理  
**Execution Mode:** `cloud_mcp`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Multi-Registry Hub is a pure-Python 3.12 standard-library plugin that merges multiple SuperAI/MCP plugin registry indexes, resolves duplicates deterministically by trust weight and SemVer 2.0.0 version order, performs bilingual (English + Chinese) intent/category search with weighted ranking, and computes registry diffs.

多源插件索引聚合中心是一个基于纯 Python 3.12 标准库的插件，用于合并多个 SuperAI/MCP 插件源索引、按信任权重与 SemVer 2.0.0 版本确定性去重、执行中英文意图与分类检索排序，并生成索引差异报告。

## Features / 核心特性

- **Multi-source merge & deduplication / 多源合并与去重**: Resolves colliding `id` or `slug` entries using trust weight, `zero_trust_verified` status, SemVer precedence, and metadata completeness, recording every decision in `conflicts`.
- **Bilingual search & ranking / 中英文检索与排序**: Tokenizes ASCII terms and CJK substrings/bigrams across names, summaries, slugs, and `intent_tags`, supporting category, `execution_mode`, `compat`, and Zero-Trust filters.
- **Registry diffing / 索引差异比对**: Identifies `added`, `removed`, `upgraded`, `downgraded`, `metadata_changed`, and `unchanged` plugins between two snapshots.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `merge_registries` | Merge multiple registry objects into one deduplicated index with category counts and conflict log. |
| `search_plugins` | Search and rank plugins by bilingual query, category, execution mode, compatibility, and verification status. |
| `registry_diff` | Compare a base registry against a target registry to classify version and metadata changes. |

## CLI Usage / 命令行用法

```text
python src/multi_registry_hub.py --list-tools
python src/multi_registry_hub.py --tool merge_registries --args '{"registries":[{"name":"official","priority":10,"plugins":[]}]}'
python src/multi_registry_hub.py --tool search_plugins --args '{"plugins":[],"query":"rollback"}'
```

## Python API Example / Python 调用示例

```python
from src.multi_registry_hub import handle_tool

res = handle_tool(
    "merge_registries",
    {
        "registries": [
            {"name": "core", "priority": 10, "plugins": [{"id": "superai-demo", "slug": "demo", "version": "1.0.0", "category": "插件市场与管理", "zero_trust_verified": True}]},
            {"name": "mirror", "priority": 5, "plugins": [{"id": "superai-demo", "slug": "demo", "version": "1.2.0", "category": "插件市场与管理"}]},
        ]
    },
)
assert res["ok"] is True
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
