# Token-Budget Batch Job Slicer & Cost Pack / 大模型批处理任务切片与成本封包器

`superai-llm-batch-chunker` is a pure Python stdlib MCP plugin for packing large JSONL inference jobs into provider-safe shards (respecting max bytes, max requests, and max queued tokens), estimating batch-API discounts, and building retry manifests for failed `custom_id` items.

`superai-llm-batch-chunker` 是一个纯 Python 标准库实现的 MCP 插件，用于将大规模 JSONL 批处理推理作业按文件大小、请求行数和 Token 总量切分成安全分片，估算批处理折扣收益并生成失败重试清单。

## Tools / 工具列表

1. **`slice_batch_jobs`** — Pack request items into shards respecting `max_requests_per_shard`, `max_bytes_per_shard`, and `max_tokens_per_shard`, flagging oversized items and duplicate `custom_id`s.
   - 按行数、字节数与 Token 上限切分任务，标出超限条目与重复 `custom_id`。
2. **`estimate_batch_pack_cost`** — Compute realtime vs. discounted batch cost and expected turnaround for a sliced job manifest.
   - 计算切片任务的实时基线成本、批处理折后成本与净节省金额。
3. **`build_retry_manifest`** — Filter original job items against a failed `custom_id` list to produce a clean retry shard plan with backoff metadata.
   - 依据失败 `custom_id` 列表筛选待重试条目，生成幂等重试分片清单。
4. **`validate_shard_limits`** — Check pre-sliced shard summaries against provider upload constraints (size, line count, token budget, duplicate IDs).
   - 校验已有分片摘要是否满足上传约束并给出阻断项列表。

## CLI Usage / 命令行用法

```bash
python -m src.llm_batch_chunker --list-tools

python -m src.llm_batch_chunker --tool slice_batch_jobs --args '{"items":[{"custom_id":"r1","prompt":"hello world","max_output_tokens":100},{"custom_id":"r2","prompt":"summarize quarterly spend","max_output_tokens":200}],"max_requests_per_shard":1}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided JSONL item lists.
