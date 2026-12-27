# Vector Embedding & Index Storage Cost Planner / 向量嵌入与索引存储成本规划器

`superai-embed-cost-planner` is a pure Python stdlib MCP plugin for planning RAG vector pipeline costs: chunking volumes, initial and recurring re-embedding spend, HNSW/IVF/Flat index RAM and disk footprints across dimensions (384–3072), and quantization trade-offs (`fp32`, `fp16`, `int8`, `binary`).

`superai-embed-cost-planner` 是一个纯 Python 标准库实现的 MCP 插件，用于规划 RAG 向量管线成本：计算切片数量、首次与增量重嵌入费用、不同索引类型（HNSW/IVF/Flat）在 FP32/FP16/INT8/二值量化下的内存与磁盘占用。

## Tools / 工具列表

1. **`estimate_embedding_fees`** — Estimate chunk counts (accounting for overlap), initial corpus ingestion cost, monthly churn re-embedding, and query-embedding fees.
   - 估算切片总数（含重叠率）、首次入库费用、月度更新重算与在线查询嵌入费用。
2. **`estimate_index_footprint`** — Calculate raw vector bytes, HNSW graph/IVF overhead, metadata bytes, RAM requirement, disk footprint, and monthly infra hosting cost.
   - 计算原始向量、HNSW 图结构/IVF 倒排开销、元数据、内存/磁盘占用及月度托管成本。
3. **`compare_quantization_options`** — Compare `fp32`, `fp16`, `int8`, and `binary` quantization footprints, savings percentage, and approximate recall retention guidance.
   - 横向对比 FP32、FP16、INT8 与二值量化的内存节省率及召回保持参考。
4. **`plan_rag_index_budget`** — Combine ingestion, ongoing query/churn spend, and index hosting into a 12-month TCO plan with optimization recommendations.
   - 联合入库、查询/更新与索引托管成本，生成 12 个月总拥有成本（TCO）预算规划。

## CLI Usage / 命令行用法

```bash
python -m src.embed_cost_planner --list-tools

python -m src.embed_cost_planner --tool estimate_index_footprint --args '{"vector_count":5000000,"dimensions":1536,"index_type":"hnsw","quantization":"int8"}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied corpus and infrastructure parameters.
