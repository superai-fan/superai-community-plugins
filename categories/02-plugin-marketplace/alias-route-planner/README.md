# Alias & Intent Route Planner / 插件意图标签冲突与路由规划器

Pure-Python 3.12 stdlib plugin intent-tag overlap analyzer, query ambiguity detector, disambiguating tag suggester, and Top-K routing evaluator.
纯 Python 3.12 标准库离线插件路由规划插件，支持标签重叠矩阵分析、查询歧义检测、差异化标签推荐、Top-K 准确率与别名路由表构建。

- Homepage: <https://superai.fan/plugins/alias-route-planner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tag Overlap Matrix**: Compute pairwise Jaccard similarity and shared intent tags across a plugin catalog to locate colliding pairs.
  **标签重叠矩阵**：计算插件间的 Jaccard 相似度与共享意图标签，定位高重叠冲突对。
- **Query Ambiguity Detection**: Score bilingual EN/ZH queries (token + substring + CJK bigram matching) and flag queries where top-1 vs top-2 margin is too narrow.
  **查询歧义检测**：支持中英双语匹配评分并识别排名相近的高歧义查询。
- **Disambiguating Tag Suggestions**: Propose unique differentiating tags drawn from each plugin's slug, name, and summary terms.
  **消歧标签推荐**：基于标识与摘要提取差异化候选标签。
- **Top-K Routing Accuracy & Alias Table**: Measure Top-1, Top-K hit rates, and MRR on labeled query sets, and build a deterministic collision-free alias table.
  **Top-K 路由评估与别名表**：输出 Top-1/Top-K 命中率、MRR 指标与无冲突别名路由表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_tag_overlap_matrix` | Compute pairwise Jaccard similarity and shared intent tags across plugins. |
| `detect_query_ambiguity` | Rank candidate plugins for sample queries and flag narrow top-1/top-2 margins. |
| `suggest_disambiguating_tags` | Recommend differentiating EN/ZH tags for overlapping plugin pairs. |
| `evaluate_routing_accuracy` | Compute Top-1, Top-K accuracy, and MRR on labeled query-to-plugin pairs. |
| `build_alias_route_table` | Build a deterministic alias -> plugin_id table flagging unresolved collisions. |

## CLI Usage / 命令行用法

```bash
python -m src.alias_route_planner --list-tools
python -m src.alias_route_planner --tool compute_tag_overlap_matrix --args '{"catalog": [{"id": "a", "intent_tags": ["sql", "lint"]}, {"id": "b", "intent_tags": ["sql", "format"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.alias_route_planner import handle_tool

catalog = [
    {"id": "superai-sql-lint", "slug": "sql-lint", "intent_tags": ["sql", "lint", "校验"]},
    {"id": "superai-sql-fmt", "slug": "sql-fmt", "intent_tags": ["sql", "format", "格式化"]},
]
out = handle_tool("detect_query_ambiguity", {"catalog": catalog, "queries": ["sql"]})
print(out["ok"], out["result"]["ambiguous_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
