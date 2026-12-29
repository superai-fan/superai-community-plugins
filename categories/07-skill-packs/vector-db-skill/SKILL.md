---
name: vector-db-skill
description: Bilingual vector-DB and hybrid-RAG architecture review skill for auditing HNSW/IVF parameters, metadata pre-filtering, quantization recall, memory sizing, and re-indexing SLAs.
---

# Vector-DB & Hybrid-RAG Architecture Skill / 向量数据库与混合检索架构技能包

## When to Use / 适用场景
- Designing semantic search or hybrid BM25 + dense vector RAG pipelines over growing corpora.
- Sizing RAM for quantized HNSW/IVF indexes, troubleshooting selective filter recall drops, or planning embedding upgrades.
- 在向量库选型、HNSW/IVF 参数调优、元数据预过滤与量化内存估算、以及嵌入模型切换重建索引时使用。

## Workflow / 标准评审流程
1. **Audit Index Params / 审计索引参数**: Call `audit_vector_index_params` to validate `hnsw` (`m`, `ef_construction`, `ef_search`) or `ivf` (`nlist`, `nprobe`), distance metric, and embedding dimensions.
2. **Audit Hybrid & Pre-Filter / 审计混合检索与预过滤**: Call `audit_hybrid_prefilter` to confirm pre-filtering on high-selectivity filters, indexed payload keys, tenant scoping, and hybrid RRF fusion.
3. **Estimate RAM & Quantization / 估算内存与量化开销**: Call `estimate_vector_memory` across `fp32`, `fp16`, `int8`, or `pq` compression plus HNSW graph overhead.
4. **Audit Re-Indexing SLA / 审计重建索引 SLA**: Call `audit_reindex_sla` to verify versioned embedding names, shadow index builds, atomic alias swaps, and rollback windows.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_vector_db_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Balanced HNSW/IVF params**: `ef_search >= top_k` and `m` / `ef_construction` sized for target recall (>= 0.92).
- [ ] **Pre-filtered & tenant-safe**: High-selectivity and tenant filters run pre-ANN with indexed metadata keys.
- [ ] **Memory budgeted**: Vector + quantization + HNSW edge overhead fits RAM ceiling with headroom.
- [ ] **Zero-downtime re-index**: Embedding model version tracked; shadow build swaps via collection alias.

## Example / 调用示例
```json
{
  "tool": "estimate_vector_memory",
  "args": {
    "vector_count": 1000000,
    "dimensions": 768,
    "quantization": "int8",
    "hnsw_m": 16
  }
}
```
