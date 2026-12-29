# Vector Index Memory, Latency & Recall Lab (`superai-rag-index-budget`)

**English** | Pure Python 3.12 stdlib MCP plugin that sizes Flat, HNSW, and IVF-PQ vector indexes across corpus scales, dimensions, and quantization modes, modeling memory footprints, shard counts, build times, and recall-vs-latency trade-offs.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按语料规模、向量维度与量化模式估算 Flat、HNSW 与 IVF-PQ 向量索引的内存占用、分片规划、构建耗时以及召回率与延迟权衡。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `estimate_index_memory` | Size Flat/HNSW/IVF-PQ RAM + metadata overhead in MB/GB / 估算三种索引的内存与元数据开销 |
| `compare_index_strategies` | Compare Flat, HNSW, and IVF-PQ trade-offs side by side / 横向对比 Flat、HNSW 与 IVF-PQ 的容量与速度 |
| `plan_shard_layout` | Compute shard count, replicas, and cluster RAM budget / 根据单分片上限与副本数规划分片拓扑 |
| `recommend_index_config` | Recommend index type and quantization for target constraints / 根据内存与延迟目标推荐索引方案 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_index_budget --list-tools
python -m src.rag_index_budget --tool compare_index_strategies --args '{"num_vectors":1000000,"dimensions":1024}'
```
