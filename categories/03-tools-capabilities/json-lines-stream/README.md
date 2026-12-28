# JSON Lines Stream Processor / JSONL 流式处理与分析器

Pure-Python 3.12 stdlib NDJSON/JSONL workbench for fault-tolerant parsing, predicate filtering, projection/flattening, schema inference, deduplication, and shard partitioning.
纯 Python 3.12 标准库 NDJSON/JSONL 流式处理工具，支持逐行容错解析、条件过滤、字段投影与扁平化、统一模式推断、去重及确定性分片，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Fault-Tolerant Parsing**: Validates line-by-line JSON objects/values, skips blanks, isolates malformed lines with exact line numbers and diagnostics, and computes validity ratios.
  **逐行容错解析**：精确报告损坏行号与原因，输出合法记录集合与解析统计。
- **Predicate Filtering & Projection**: Filters records by nested dotted paths (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `contains`, `exists`, `in`, `regex`) and projects or flattens keys.
  **过滤、投影与扁平化**：支持多条件组合筛选嵌套字段并导出裁剪后的 JSONL。
- **Unified Schema Inference**: Scans all records to summarize observed JSON types, null/missing ratios, type conflicts, and sample values per dotted path.
  **统一 Schema 推断**：自动识别字段类型冲突、空值率与覆盖率。
- **Deduplication & Sharding**: Deduplicates by single or composite keys (`first`/`last`) and partitions records deterministically via round-robin or SHA-256 key hashing.
  **去重与确定性分片**：支持保留首条/末条去重与轮询或哈希分片。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_jsonl` | Parse and validate JSONL/NDJSON text with line-level error recovery. |
| `filter_jsonl` | Filter JSONL records with dotted-path predicate rules. |
| `project_flatten_jsonl` | Project selected fields and/or flatten nested JSONL objects. |
| `infer_jsonl_schema` | Infer unified field schema, types, null rates, and conflicts. |
| `dedupe_partition_jsonl` | Deduplicate records by key fields and/or partition into deterministic shards. |

## CLI Usage / 命令行用法

```bash
python -m src.json_lines_stream --list-tools
python -m src.json_lines_stream --tool infer_jsonl_schema --args '{"jsonl_text": "{\"id\":1,\"ok\":true}\n{\"id\":\"2\",\"ok\":false}\n"}'
```

## Python API Example / Python 调用示例

```python
from src.json_lines_stream import handle_tool

out = handle_tool(
    "filter_jsonl",
    {"jsonl_text": "{\"id\":1,\"level\":\"error\"}\n{\"id\":2,\"level\":\"info\"}\n", "predicates": [{"field": "level", "op": "eq", "value": "error"}]},
)
print(out["ok"], out["result"]["matched_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
