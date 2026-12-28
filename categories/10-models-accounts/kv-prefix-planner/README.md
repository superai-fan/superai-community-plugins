# KV Prefix Cache Planner / KV 前缀缓存规划器

Pure-Python 3.12 stdlib prompt-caching and KV-prefix reuse optimizer for multi-turn and agentic LLM workloads.
纯 Python 3.12 标准库提示词缓存与 KV 前缀复用优化器，面向多轮对话与 Agent 场景分析前缀命中率、易变片段与 Token 节省。

- Homepage: <https://superai.fan/plugins/kv-prefix-planner>
- License: MIT

## Features / 核心功能

- **Prefix/Suffix Segmentation**: Computes longest common prefix across a batch of prompts/messages and splits each into cacheable prefix vs dynamic suffix.
  **前缀/后缀切分**：计算批量提示词的最长公共前缀，精确划分可缓存前缀与动态后缀。
- **Volatile Cache-Breaker Detection**: Flags timestamps, ISO dates, UUIDs, hex request IDs, and changing counters embedded in early prompt segments that invalidate KV caches.
  **易变缓存破坏者检测**：识别位于前缀区域的时间戳、ISO 日期、UUID、随机十六进制 ID 等破坏缓存命中的字段。
- **Breakpoint Placement & Reordering**: Suggests optimal cache breakpoint positions and reorders independent context blocks (stable first, volatile last).
  **缓存断点与重排建议**：自动将稳定块前置、易变块后置，并推荐符合最小 Token 阈值的缓存断点。
- **Savings Estimation**: Estimates cache read/write token counts, hit ratios, and cost savings over repeated calls.
  **节省收益估算**：结合缓存写入倍率与命中读取折扣估算总体 Token 与成本节省比例。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_prefix_reuse` | Compute common stable prefix, dynamic suffixes, and cache-hit token ratio across prompts. |
| `detect_cache_breakers` | Scan early prompt text for timestamps, UUIDs, hex IDs, and dynamic counters. |
| `optimize_block_order` | Reorder labeled prompt blocks (stable first, volatile last) and place cache breakpoints. |
| `estimate_cache_savings` | Estimate cost and effective input tokens for cached vs uncached repeated workloads. |
| `segment_messages` | Partition a multi-turn message list into stable prefix vs dynamic tail given a breakpoint index. |

## CLI Usage / 命令行用法

```bash
python -m src.kv_prefix_planner --list-tools
python -m src.kv_prefix_planner --tool detect_cache_breakers --args '{"text": "Now: 2026-12-26T10:00:00Z You are a helpful assistant."}'
```

## Python API Example / Python 调用示例

```python
from src.kv_prefix_planner import handle_tool

out = handle_tool(
    "analyze_prefix_reuse",
    {"prompts": ["System rules: be concise. User: hi", "System rules: be concise. User: bye"]},
)
print(out["ok"], out["result"]["cache_hit_token_ratio"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
