# Vector-DB & Hybrid-RAG Architecture Skill / 向量数据库与混合检索架构技能包

Offline vector-DB and hybrid-RAG architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线向量数据库与混合检索（Hybrid-RAG）架构评审技能包，零网络调用，覆盖 HNSW/IVF 参数审计、元数据预过滤、量化内存测算与零停机重建索引 SLA 检查。

## Features / 核心特性
- **Index parameter auditor**: Validate HNSW (`m`, `ef_construction`, `ef_search`) and IVF (`nlist`, `nprobe`) settings plus distance metrics.
- **Hybrid & pre-filter checker**: Catch post-filter recall collapses, unindexed filter keys, missing tenant isolation, and absent BM25/RRF fusion.
- **Memory & quantization estimator**: Size RAM (GB) across `fp32`, `fp16`, `int8`, `binary`, and `pq` plus HNSW adjacency graph overhead.
- **Re-indexing SLA auditor**: Verify model version tags, shadow builds, atomic alias swap, tombstone cleanup, and recall regression checks.
- **Markdown sign-off report**: Combine all checks into a crisp RAG architecture review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_vector_index_params` | Audit HNSW/IVF parameters, distance metric, and top-k recall settings. |
| `audit_hybrid_prefilter` | Check metadata pre-filtering, tenant isolation, payload indexes, and hybrid fusion. |
| `estimate_vector_memory` | Estimate RAM footprint (GB) for quantized vectors and HNSW graph overhead. |
| `audit_reindex_sla` | Audit shadow-index builds, alias swaps, model versioning, and rollback plans. |
| `render_vector_db_review` | Render a Markdown vector-DB & hybrid-RAG architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.vector_db_skill --list-tools
python -m src.vector_db_skill --tool estimate_vector_memory --args '{"vector_count":500000,"dimensions":1024,"quantization":"int8","hnsw_m":16}'
```

## Python API / Python 调用示例
```python
from src.vector_db_skill import handle_tool

res = handle_tool(
    "audit_vector_index_params",
    {"index_type": "hnsw", "metric": "cosine", "dimensions": 768, "top_k": 20, "hnsw_m": 16, "ef_construction": 200, "ef_search": 64},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
