# Token-Bucket & Leaky-Bucket Burst Modeler / 令牌桶与漏桶突发限流建模器

`superai-rate-burst-model` is a pure Python stdlib MCP plugin providing discrete-time simulation of token-bucket, leaky-bucket, and sliding-window rate limiters with drop rates, p95 wait latency, and safe burst headroom sizing.

`superai-rate-burst-model` 是一个纯 Python 标准库实现的 MCP 插件，用于离散时间仿真令牌桶、漏桶与滑动窗口限流策略，量化丢弃率、P95 等待延时与安全突发余量。

## Tools / 工具列表

1. **`simulate_token_bucket`** — Simulate a refill-rate + burst-capacity token bucket over discrete arrival ticks with optional token weights per tick.
   - 按离散时间步仿真带补充速率与突发容量的令牌桶，支持自定义每步请求/Token 消耗权重。
2. **`simulate_leaky_bucket`** — Simulate a fixed-outflow-rate leaky bucket queue with bounded buffer, reporting served/dropped counts, peak queue depth, and p50/p95 wait ticks.
   - 仿真恒定流出速率与有限缓冲队列的漏桶模型，输出通过数、丢弃数、峰值深度与 P50/P95 等待时延。
3. **`simulate_sliding_window`** — Simulate a rolling window counter over discrete ticks and report throttled ticks, drop rate, and peak window occupancy.
   - 仿真滑动窗口限流器，统计被限流时间步、丢弃率及窗口峰值占用率。
4. **`compare_limiters_and_size_burst`** — Run all three limiters side-by-side on the same traffic trace and recommend the minimum token-bucket burst capacity meeting a target drop rate.
   - 对同一流量序列横向对比三种限流器，并反推满足目标丢弃率的最小安全突发容量。

## CLI Usage / 命令行用法

```bash
python -m src.rate_burst_model --list-tools

python -m src.rate_burst_model --tool simulate_token_bucket --args '{"arrivals":[20,20,5,5,5],"refill_rate":10,"capacity":25}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided traffic arrival arrays.
