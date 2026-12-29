# WAF Rate-Limit & Bot-Burst Simulator / WAF 限流与机器人突发模拟器

Deterministic offline simulator for sliding-window, fixed-window, and token-bucket WAF rate-limiting policies. Replays labeled synthetic request traces to measure bot block rate, human false-positive rate, and optimal thresholds. Pure Python 3.12 stdlib, zero network calls.

用于滑动窗口、固定窗口与令牌桶 WAF 限流策略的确定性离线模拟器，回放带标签的合成请求轨迹以衡量机器人拦截率、正常流量误拦率并寻优阈值。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Token Bucket Simulation**: Replay per-client requests with refill rate, burst capacity, and optional ban cooldown.
- **Sliding Window Counter**: Exact timestamp deque per client key (or client + route) enforcing `max_requests` per `window_sec`.
- **Fixed Window Simulation**: Compare classic fixed-window boundary bursts against sliding-window precision.
- **Precision / Recall / FPR**: Compute true positives (blocked bots), false positives (blocked legitimate users), recall, and F1.
- **Threshold Sweep Tuner**: Sweep candidate request limits or bucket capacities to recommend the lowest-FPR rule meeting your block-rate target.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `simulate_sliding_window` | Replay trace under exact sliding-window limit / 按滑动窗口限流回放请求轨迹 |
| `simulate_token_bucket` | Replay trace under token-bucket rate and burst / 按令牌桶速率与突发容量回放 |
| `simulate_fixed_window` | Replay trace under fixed-window boundary limit / 按固定窗口限流回放对比 |
| `compare_algorithms` | Compare all three algorithms on the same trace / 横向对比三种限流算法表现 |
| `tune_window_threshold` | Sweep thresholds to balance block rate and FPR / 扫描最优限流阈值 |

## CLI Usage / 命令行用法

```bash
python -m src.waf_ratelimit_sim --list-tools
python -m src.waf_ratelimit_sim --tool simulate_sliding_window --args '{"events":[{"ts":0,"client":"c1","label":"human"},{"ts":1,"client":"c1","label":"human"}],"window_sec":10,"max_requests":1}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

events = [{"ts": i * 0.1, "client": "bot-a", "label": "bot"} for i in range(10)]
res = handle_tool("simulate_sliding_window", {"events": events, "window_sec": 5, "max_requests": 3})
print(res["ok"], res["result"]["metrics"]["block_rate"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
