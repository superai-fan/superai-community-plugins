# JSON Payload Budget Pruner / JSON 载荷预算裁剪器

Pure-Python 3.12 stdlib token-budget trimmer for large JSON tool outputs: enforces max depth, head/tail array sampling, long-string truncation, priority key retention, and structural skeleton summaries.
纯 Python 3.12 标准库 JSON 载荷预算裁剪器，面向大模型工具返回值提供深度裁剪、数组首尾采样、长字符串截断、优先键保留及骨架摘要统计。

- Homepage: <https://superai.fan/plugins/json-tree-pruner>
- License: MIT

## Features / 核心功能

- **Deterministic Structural Pruning**: Caps nesting depth (`max_depth`), object key fan-out (`max_keys`), array lengths (`head`/`tail` sampling), and long string sizes (`max_str_len`) with explicit truncation markers.
  **确定性结构裁剪**：限制嵌套深度、对象键数、数组首尾采样及字符串长度，并保留清晰的截断标记。
- **Priority-Key Preservation**: Always retains critical keys (`id`, `status`, `error`, `message`, etc.) before dropping low-priority fields.
  **优先键保留**：优先保护关键字段（如 `id`、`status`、`error`）不被裁剪。
- **Budget-Fit Adaptive Loop**: Tightens limits progressively until the serialized JSON fits within `target_tokens`.
  **自适应 Token 预算拟合**：自动收紧参数直至序列化后的 JSON 满足目标 Token 上限。
- **Tree Profiling & Skeleton**: Computes depth, node count, heaviest paths, and type skeletons without mutating payloads.
  **结构画像与骨架提取**：统计树深度、节点数、最大字段路径及类型骨架。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `prune_json` | Trim a JSON value with explicit depth, key, array head/tail, and string caps plus telemetry. |
| `fit_token_budget` | Adaptively tighten pruning caps until serialized JSON fits within `target_tokens`. |
| `profile_json_tree` | Measure depth, node counts, estimated tokens, and heaviest paths in a JSON payload. |
| `extract_skeleton` | Summarize a JSON payload into a compact schema-like type skeleton. |

## CLI Usage / 命令行用法

```bash
python -m src.json_tree_pruner --list-tools
python -m src.json_tree_pruner --tool prune_json --args '{"data": {"id": 1, "items": [1, 2, 3, 4, 5, 6]}, "array_head": 2, "array_tail": 1}'
```

## Python API Example / Python 调用示例

```python
from src.json_tree_pruner import handle_tool

out = handle_tool("prune_json", {"data": {"ok": True, "logs": list(range(50))}, "array_head": 2, "array_tail": 1})
print(out["ok"], out["result"]["telemetry"]["reduction_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
