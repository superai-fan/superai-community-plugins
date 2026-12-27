# Historical Test-Timing CI Shard Balancer (`ci-shard-balancer`)

基于历史耗时的 CI 测试分片均衡器 — Pure Python stdlib MCP plugin partitioning test files across N CI runners via Longest-Processing-Time-first (LPT) bin-packing, benchmarking makespan against round-robin sharding, and recommending optimal runner counts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `balance_ci_shards` | Partition tests into N balanced shards using LPT packing with default fallback for new tests. | 采用 LPT 装箱将测试均衡分配到 N 个分片（支持新用例默认耗时）。 |
| `compare_with_round_robin` | Compare LPT makespan and balance efficiency against naive alphabetical round-robin. | 对比 LPT 分片与简单轮询分片的最大耗时与均衡率增益。 |
| `recommend_shard_count` | Sweep runner counts (1..max_shards) to find optimal parallelism meeting a target SLA. | 扫描运行器数量以寻找满足目标时长 SLA 的性价比最优分片数。 |
| `render_shard_plan_md` | Output a Markdown CI shard assignment plan with per-runner load breakdown. | 输出包含各运行器耗时明细的 Markdown 分片执行计划。 |

## CLI Usage / 命令行用法

```bash
python -m src.ci_shard_balancer --list-tools
python -m src.ci_shard_balancer --tool balance_ci_shards --args '{"timings":{"tests/a.py":10,"tests/b.py":8,"tests/c.py":2},"shard_count":2}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure scheduling math over JSON timings; zero network, filesystem, or subprocess access.
