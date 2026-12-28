# HTTP ETag Conditional Simulator / HTTP ETag 条件请求模拟器

Pure-Python 3.12 stdlib RFC 9110 HTTP conditional-request evaluator and ETag toolkit.
纯 Python 3.12 标准库 RFC 9110 HTTP 条件请求评估与 ETag 工具插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 9110 Precedence Engine**: Evaluates `If-Match`, `If-Unmodified-Since`, `If-None-Match`, and `If-Modified-Since` in exact RFC order, outputting `200`/`204`/`304`/`412` verdicts.
  **RFC 9110 优先级判定**：严格按照规范顺序评估条件请求头，返回 `200`/`304`/`412` 结论与原因链。
- **Strong vs Weak ETag Comparison**: Implements both strong comparison (for `If-Match`) and weak comparison (for `If-None-Match`) plus `*` wildcard handling.
  **强/弱 ETag 比较**：准确实现强比较与弱比较及 `*` 通配符语义。
- **ETag Generator**: Computes deterministic strong or weak SHA-256-based ETags for text payloads.
  **ETag 生成器**：基于 SHA-256 为文本内容生成确定性强/弱 ETag。
- **Optimistic Concurrency & Timeline Replay**: Simulates sequences of reads and conditional writes (`PUT`/`PATCH`/`DELETE`) to verify lost-update protection.
  **乐观锁回放模拟**：回放读写请求序列，验证防覆盖并发控制效果。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_etag` | Generate a deterministic strong or weak ETag for text content. |
| `compare_etags` | Compare two ETags using RFC 9110 strong or weak comparison. |
| `evaluate_conditional_request` | Evaluate conditional headers against current validators to return `200`, `304`, or `412`. |
| `batch_evaluate_conditionals` | Evaluate a list of conditional request test cases in one call. |
| `simulate_optimistic_updates` | Replay sequential reads and conditional writes to verify concurrency safety. |

## CLI Usage / 命令行用法

```bash
python -m src.http_etag_sim --list-tools
python -m src.http_etag_sim --tool compare_etags --args '{"etag_a": "W/\"abc\"", "etag_b": "\"abc\"", "mode": "weak"}'
```

## Python API Example / Python 调用示例

```python
from src.http_etag_sim import handle_tool

out = handle_tool("evaluate_conditional_request", {"method": "GET", "current_etag": "\"v1\"", "headers": {"If-None-Match": "\"v1\""}})
print(out["ok"], out["result"]["status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
