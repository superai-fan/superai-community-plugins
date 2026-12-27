# Build Cache Hit-Rate Auditor / CI 与镜像构建缓存命中审计器

Pure-Python 3.12 stdlib offline CI and container build-cache hit-rate analyzer, volatile key linter, and ROI optimizer.
纯 Python 3.12 标准库离线 CI / 容器构建缓存命中率分析、易失性缓存键检测与收益排序插件。

- Homepage: <https://superai.fan/plugins/build-cache-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Cache Hit-Rate & Savings**: Computes overall and per-step hit rates, miss counts, wasted seconds, and byte-transfer savings from structured build events or BuildKit-style logs.
  **命中率与节省评估**：计算步骤/层缓存命中率、未命中耗时浪费及字节节省。
- **Volatile Key Auditor**: Flags unstable cache key patterns such as timestamps, commit SHAs, random IDs, `:latest` tags, and unpinned globs.
  **易失键风险审计**：识别时间戳、提交 SHA、随机值、`:latest` 标签等破坏缓存复用的键名。
- **Cascade Invalidation Detection**: Identifies early-stage misses that invalidate downstream cached layers/steps and estimates recovery ROI.
  **级联失效定位**：定位前置层失效导致的下游连带重跑并评估修复收益。
- **Before/After Comparison**: Quantifies hit-rate delta and build-time savings between two cache telemetry snapshots.
  **前后对比评估**：量化优化前后命中率提升与耗时下降幅度。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_cache_events` | Analyze structured step/layer cache events for hit rate, wasted time, and cascade misses. |
| `parse_build_log` | Parse BuildKit-style text logs containing `CACHED` / duration lines into cache events. |
| `audit_cache_keys` | Detect volatile or unpinned CI cache key patterns reducing reuse. |
| `rank_cache_fixes` | Rank highest-ROI caching optimizations based on wasted duration and downstream fanout. |
| `compare_snapshots` | Compare baseline vs optimized cache event sets and report time/hit-rate delta. |

## CLI Usage / 命令行用法

```bash
python -m src.build_cache_audit --list-tools
python -m src.build_cache_audit --tool audit_cache_keys --args '{"keys": ["deps-2026-12-26", "pip-sha256-abc"]}'
```

## Python API Example / Python 调用示例

```python
from src.build_cache_audit import handle_tool

out = handle_tool("audit_cache_keys", {"keys": ["node-${TIMESTAMP}", "npm-lock-hash"]})
print(out["ok"], out["result"]["volatile_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
