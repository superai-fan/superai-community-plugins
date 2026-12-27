# Prompt Cache Hit Analyzer / 提示词缓存命中分析器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-cache-hit-analyzer`
- **Category**: `用量与计费`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/cache-hit-analyzer](https://superai.fan/plugins/cache-hit-analyzer)

## Overview / 概述

**Prompt Cache Hit Analyzer** evaluates prompt-cache efficiency from offline request traces. It computes token hit rate, gross savings, cache-write overhead, and net ROI, spots volatile prefix tokens (timestamps, UUIDs, request IDs, changing key order) that break prefix matching, and simulates inter-request gaps to recommend an optimal TTL tier.

**提示词缓存命中分析器**用于离线分析提示词缓存效率，计算命中率、前缀缓存节省金额、写入溢价与净 ROI，自动识别破坏前缀匹配的易变内容（时间戳、UUID、随机编号、键序变化），并基于请求间隔模拟推荐最优 TTL 档位。

## Features / 核心功能

- Gross savings, write overhead, net savings, ROI ratio, and per-model breakdown.
- Common-prefix length calculator and volatility detector for cache-miss root-cause hints.
- TTL economics simulator comparing candidate TTL durations and write/read price multipliers.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `analyze_cache_hits` | Compute cache hit rate, prefix savings, write overhead, and net ROI breakdown. |
| `diagnose_miss_causes` | Detect volatile tokens and divergence points between prompt prefixes. |
| `recommend_cache_ttl` | Simulate inter-request idle gaps to select the highest-ROI cache TTL tier. |

## CLI Usage / 命令行用法

```bash
python src/cache_hit_analyzer.py --list-tools
python src/cache_hit_analyzer.py --tool diagnose_miss_causes --args '{"prompts":["Time: 2026-01-01T10:00:00Z system rules","Time: 2026-01-01T10:05:00Z system rules"]}'
```

## Python API Example / Python 调用示例

```python
from src.cache_hit_analyzer import handle_tool

events = [
    {"prompt_tokens": 4000, "cached_tokens": 0, "cache_write_tokens": 4000},
    {"prompt_tokens": 4200, "cached_tokens": 4000, "cache_write_tokens": 0},
]
res = handle_tool("analyze_cache_hits", {"events": events, "input_per_1m": 3.0})
print(res["result"]["roi"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
