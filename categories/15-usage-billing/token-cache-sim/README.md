# Prefix Cache TTL & Hit-Rate Cost Simulator / 提示词前缀缓存 TTL 与省费模拟器

`superai-token-cache-sim` is a pure Python stdlib MCP plugin providing discrete-event simulation of LLM prompt prefix caching across TTL tiers (5m, 1h, custom), balancing cache-write surcharges against cache-read discounts under bursty or steady arrival patterns.

`superai-token-cache-sim` 是一个纯 Python 标准库实现的 MCP 插件，用于离散事件仿真大模型前缀缓存 TTL 策略（5 分钟、1 小时或自定义），权衡缓存写入溢价与读取折扣并输出净节省收益。

## Tools / 工具列表

1. **`simulate_cache_ttl`** — Replay ordered request timestamps (with prefix keys and token counts) under a sliding or fixed TTL, computing hit rate, cache writes/reads, and net USD savings vs. uncached baseline.
   - 回放请求时间序列与前缀键，计算滑动/固定 TTL 策略下的命中率、读写次数与净省费金额。
2. **`compare_ttl_policies`** — Benchmark multiple TTL configurations (e.g., `5m` at 1.25× write vs. `1h` at 2.0× write) side-by-side on the same traffic trace.
   - 对同一流量轨迹横向对比多种 TTL 策略（如 5 分钟与 1 小时写入溢价档位）。
3. **`solve_breakeven_hits`** — Compute the minimum cache-read hits required per cache write to break even given write surcharge and read discount multipliers.
   - 根据写入溢价与读取折扣系数，计算每次缓存写入的盈亏平衡最少命中次数。
4. **`simulate_burst_pattern`** — Generate a synthetic burst-and-idle arrival trace and evaluate cache efficiency across configurable burst intervals and idle gaps.
   - 合成突发-空闲交替到达序列，评估不同间隔下前缀缓存的经济性。

## CLI Usage / 命令行用法

```bash
python -m src.token_cache_sim --list-tools

python -m src.token_cache_sim --tool solve_breakeven_hits --args '{"write_multiplier":1.25,"read_multiplier":0.1}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided event traces and pricing multipliers.
