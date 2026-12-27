# Catalog Search Relevance Sim / 插件市场检索相关性评测器

Pure-Python 3.12 stdlib bilingual marketplace search evaluator computing `Hit@K`, `MRR`, `NDCG@K`, zero-result rates, and tag-boost recommendations.
纯 Python 3.12 标准库离线双语检索相关性评测插件，支持标注查询基准测试、IR 指标计算、零结果分析与标签增强对比。

- Homepage: <https://superai.fan/plugins/catalog-search-sim>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Search Benchmark**: Evaluate EN/ZH queries using token, CJK bigram, tag, slug, and summary weighted scoring.
  **双语检索基准**：综合词元、中文二元组、标签与摘要权重打分排序。
- **Standard IR Metrics**: Compute `Hit@1`, `Hit@K`, `MRR`, `NDCG@K`, and zero-result rate across labeled query suites.
  **标准检索指标**：输出 `Hit@1`/`Hit@K`/`MRR`/`NDCG@K` 与零结果率。
- **Zero-Result & Tag Boosts**: Surface blind-spot queries and recommend EN/ZH `intent_tags` additions plus A/B config deltas.
  **盲区分析与增强对比**：识别漏检词并对比基线与增强配置增益。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `run_search_benchmark` | Execute queries over a plugin catalog and return top-K ranked hits. |
| `compute_ir_metrics` | Compute Hit@1, Hit@K, MRR, NDCG@K, and zero-result rate on labeled queries. |
| `find_zero_result_queries` | Identify queries with zero or weak hits and extract missing terms. |
| `suggest_tag_boosts` | Recommend EN/ZH intent-tag additions for missed or low-ranked plugins. |
| `compare_search_configs` | Compare baseline vs boosted catalog/weight configurations. |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_search_sim --list-tools
python -m src.catalog_search_sim --tool compute_ir_metrics --args '{"catalog": [{"id": "superai-sql", "slug": "sql", "intent_tags": ["sql", "query"]}], "labeled_queries": [{"query": "sql", "expected_ids": ["superai-sql"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.catalog_search_sim import handle_tool

cat = [{"id": "superai-sql", "slug": "sql", "intent_tags": ["sql", "lint"]}]
out = handle_tool("compute_ir_metrics", {"catalog": cat, "labeled_queries": [{"query": "sql lint", "expected_ids": ["superai-sql"]}]})
print(out["ok"], out["result"]["mrr"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
