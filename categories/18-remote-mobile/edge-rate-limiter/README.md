# edge-rate-limiter

**Multi-Region Rate-Limit Sync & Quota Lab** / **多区域边缘限流同步与超发误差模拟器**

Pure Python 3.12 stdlib plugin (`superai-edge-rate-limiter`, category `远程与移动端`, mode `cloud_mcp`) for modeling eventual-consistency drift, overshoot bounds, latency tradeoffs, and quota allocation across multi-PoP edge rate limiters.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_multi_pop_limiter` | Run a deterministic tick-based simulation for central, gossip, local-burst, or hybrid limiters. | 运行集中式、Gossip、本地突发或混合限流策略的确定性仿真。 |
| `compare_sync_strategies` | Compare all four sync strategies against overshoot and latency SLO targets. | 对比四种同步策略在超发率与延迟 SLO 下的综合表现。 |
| `compute_overshoot_bounds` | Calculate analytical worst-case quota overshoot bounds from sync interval and clock skew. | 根据同步周期与时钟偏移计算理论最坏超发上界。 |
| `plan_quota_allocation` | Allocate global quota across edge PoPs using equal, weighted, or headroom-reserved pools. | 按均分、加权或共享预留池方式规划多 PoP 全局配额。 |

## CLI Usage / 命令行用法

```bash
python -m src.edge_rate_limiter --list-tools
python -m src.edge_rate_limiter --tool compute_overshoot_bounds --args '{"pop_count": 6, "limit_per_window": 1000, "window_ms": 1000, "sync_interval_ms": 200}'
python -m src.edge_rate_limiter --tool compare_sync_strategies --args '{"limit_per_window": 120, "pops": [{"id": "us-west", "load_per_tick": 6, "rtt_ms": 40}, {"id": "eu-central", "load_per_tick": 5, "rtt_ms": 95}]}'
python -m src.edge_rate_limiter --tool plan_quota_allocation --args '{"global_limit": 1000, "pops": [{"id": "ap-east", "weight": 2}, {"id": "eu-west", "weight": 1}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
