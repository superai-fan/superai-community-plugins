# Distributed Cache Invalidation Skill / 分布式缓存架构与失效评审技能包

Offline distributed caching architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线分布式缓存架构与失效评审技能包，零网络调用，覆盖旁路缓存/通写/异步回写选型审计、防惊群与负缓存保护、TTL 抖动、键版本治理及内存容量估算。

## Features / 核心特性
- **Pattern suitability audit**: Evaluate `cache_aside`, `write_through`, `write_behind`, and `read_through` against strict consistency and loss-tolerance flags.
- **Herd & penetration checks**: Validate singleflight/mutex leases, short negative-cache TTLs, and Bloom filter options for hot/missing keys.
- **Key versioning & jitter linter**: Flag missing version tags, tenant leaks, zero/unbounded TTLs, and insufficient jitter.
- **Memory sizing calculator**: Estimate total MB including metadata overhead and safety headroom.
- **Markdown sign-off report**: Combine all sections into a clear caching review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_cache_pattern` | Audit caching pattern fit against durability and consistency constraints. |
| `audit_herd_and_negative` | Verify thundering-herd locks/coalescing and negative caching protections. |
| `audit_key_versioning_ttl` | Lint key version tags, tenant scoping, TTL bounds, and jitter percentages. |
| `compute_cache_sizing` | Estimate required cache RAM with overhead factor and eviction headroom. |
| `render_cache_review` | Render a Markdown distributed caching architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.cache_inval_skill --list-tools
python -m src.cache_inval_skill --tool compute_cache_sizing --args '{"entry_count":500000,"avg_value_bytes":512,"avg_key_bytes":48}'
```

## Python API / Python 调用示例
```python
from src.cache_inval_skill import handle_tool

res = handle_tool(
    "audit_cache_pattern",
    {"pattern": "cache_aside", "loss_tolerant": False, "deletes_on_write": True, "strong_consistency_needed": False},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
