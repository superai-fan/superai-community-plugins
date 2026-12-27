# Batch API JSONL Packer / 批量 API 分片打包器

Pure-Python 3.12 stdlib offline packer and shard planner for LLM Batch API JSONL jobs.
纯 Python 3.12 标准库离线大模型 Batch API JSONL 校验、去重与分片规划器。

- Homepage: <https://superai.fan/plugins/batch-api-packer>
- License: MIT

## Features / 核心功能

- **Envelope Validation**: Verifies required fields (`custom_id`, `method`, `url`, `body`), duplicate `custom_id`s, and message structure before submission.
  **信封格式校验**：在提交前校验 `custom_id` 唯一性、HTTP 方法、目标路径及消息体结构。
- **Deduplication**: Identifies identical prompt payloads via SHA-256 fingerprint and tracks canonical-to-duplicate ID maps so callers can fan out results cleanly.
  **重复提示词去重**：基于 SHA-256 哈希去重相同请求，并保留 `custom_id` 映射表便于回填结果。
- **Multi-Constraint Sharding**: Splits jobs across shards enforcing `max_lines`, `max_bytes`, and `max_tokens` limits simultaneously and emits ready-to-save JSONL chunks.
  **多约束分片打包**：同时遵守行数、字节数与 Token 上限，输出分片后的 JSONL 文本。
- **Discount & Turnaround Modeling**: Estimates sync vs batch API spend and effective turnaround throughput.
  **批处理节省估算**：对比同步与批处理价格折扣及预计耗时。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_batch` | Validate request envelopes, unique `custom_id`s, and JSONL syntax. |
| `pack_shards` | Deduplicate and pack batch requests into shards respecting line, byte, and token caps. |
| `deduplicate_requests` | Collapse duplicate prompt payloads and return canonical-to-duplicate ID mapping. |
| `estimate_batch_savings` | Estimate sync vs batch API cost, deduplication savings, and turnaround summary. |

## CLI Usage / 命令行用法

```bash
python -m src.batch_api_packer --list-tools
python -m src.batch_api_packer --tool estimate_batch_savings --args '{"input_tokens": 500000, "output_tokens": 100000, "input_cost_per_1m": 3.0, "output_cost_per_1m": 15.0}'
```

## Python API Example / Python 调用示例

```python
from src.batch_api_packer import handle_tool

reqs = [{"custom_id": "r1", "method": "POST", "url": "/v1/chat/completions", "body": {"model": "demo", "messages": [{"role": "user", "content": "hi"}]}}]
out = handle_tool("pack_shards", {"requests": reqs, "max_lines": 10})
print(out["ok"], out["result"]["shard_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
