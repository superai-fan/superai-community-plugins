# Mem Quota Planner / 分层记忆容量与压缩规划器

Pure-Python 3.12 stdlib tiered memory storage capacity, compression, and cost-vs-recall planner.
纯 Python 3.12 标准库离线分层记忆存储容量、压缩率与成本权衡规划工具。

- Homepage: <https://superai.fan/plugins/mem-quota-planner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Hot / Warm / Cold Tiering**: Assigns memory records to retention tiers by age, access count, and pin status, enforcing quota thresholds per tier.
  **热/温/冷分层**：按年龄、访问频次与置顶规则将记忆划分至三级存储并校验配额水位。
- **Real Compression Estimation**: Uses stdlib `zlib` across sample payloads to measure true compression ratio and projected warm/cold byte savings.
  **真实压缩比估算**：基于标准库 `zlib` 实测样本压缩率并预测存储节省量。
- **Monthly Growth Forecast**: Projects linear or compound byte/item growth over N months and flags exact quota-exhaustion months.
  **按月增长预测**：预测未来 N 个月的线性或复合容量增长并预警配额耗尽月份。
- **Cost vs Recall Trade-Offs**: Compares candidate tier policies on monthly storage cost, effective retention/recall factor, and eviction pressure.
  **成本与召回权衡**：对比不同留存策略下的月度成本、估算召回覆盖率与驱逐压力。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `assign_tiers` | Classify memories into `hot`, `warm`, `cold`, or `evict` tiers and report byte usage. |
| `estimate_compression` | Measure real `zlib` compression ratios on sample memory payloads. |
| `forecast_growth` | Project monthly storage usage and flag quota exhaustion month. |
| `check_quotas` | Evaluate tier byte/item counts against soft-warning and hard-eviction thresholds. |
| `compare_tier_plans` | Compare candidate tiering configs on estimated cost vs recall retention score. |

## CLI Usage / 命令行用法

```bash
python -m src.mem_quota_planner --list-tools
python -m src.mem_quota_planner --tool forecast_growth --args '{"current_mb": 100, "monthly_growth_mb": 30, "quota_mb": 250, "months": 8}'
```

## Python API Example / Python 调用示例

```python
from src.mem_quota_planner import handle_tool

out = handle_tool("estimate_compression", {"payloads": ["memory record " * 40]})
print(out["ok"], out["result"]["compression_ratio"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
