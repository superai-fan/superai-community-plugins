# Token Revocation Strategy Simulator / 令牌吊销策略模拟器

Deterministic simulator for comparing JWT/session token invalidation architectures across lookup latency, memory footprint, false-positive rate, and exposure window. Pure Python 3.12 stdlib, zero network calls.

用于对比 JWT/会话令牌失效架构的确定性模拟器，从查询延迟、内存占用、误判率与暴露窗口评估不同方案。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Bloom Filter Sizing**: Compute optimal bit size, hash count, memory KB, and actual false-positive rate for revoked JTIs.
- **JTI Denylist Simulation**: Estimate exact-set memory, lookup p95 latency, propagation lag, and replication cost.
- **Short-TTL + Refresh Rotation**: Model exposure windows, refresh traffic amplification, and reuse-detection guarantees.
- **Strategy Comparison**: Side-by-side weighted ranking of `jti_denylist`, `bloom_filter`, and `short_ttl_rotation` under SLA constraints.
- **In-Memory Bloom Check**: Demonstrate actual deterministic Bloom insertion/membership probing for a sample batch of JTIs.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `size_bloom_revocation` | Compute optimal Bloom filter bits, hashes, and bytes / 计算布隆吊销过滤器最优参数 |
| `model_jti_denylist` | Estimate memory, latency, and exposure for exact denylist / 建模精确 JTI 黑名单开销 |
| `model_short_ttl_rotation` | Model exposure window and refresh load for short TTL / 建模短 TTL 刷新轮换开销 |
| `compare_strategies` | Rank all three strategies against target SLAs / 按 SLA 约束对比并排序三种策略 |
| `simulate_bloom_probe` | Run deterministic Bloom filter insert and probe check / 运行确定性布隆插入与查询演示 |

## CLI Usage / 命令行用法

```bash
python -m src.token_revocation_sim --list-tools
python -m src.token_revocation_sim --tool size_bloom_revocation --args '{"revoked_count":50000,"target_fpr":0.001}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compare_strategies",
    {"rps": 5000, "active_tokens": 200000, "revocations_per_hour": 1200, "max_exposure_sec": 30},
)
print(res["ok"], res["result"]["recommended"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
