# Traffic Shaper Comparator / 流量整形算法对比模拟器

Pure-Python 3.12 stdlib simulator comparing Token-Bucket, Leaky-Bucket, and GCRA traffic-shaping algorithms on bursty event traces.
纯 Python 3.12 标准库流量整形算法对比模拟器，支持令牌桶、漏桶与 GCRA 算法的突发流量仿真与平滑度量化对比。

- Homepage: <https://superai.fan/plugins/rate-shaper-token>
- License: MIT

## Features / 核心功能

- **Token-Bucket Shaper**: Models burst absorption, refill pacing, and `retry_after_ms` hints.
  **令牌桶整形**：建模突发吸收、匀速补充与重试等待提示。
- **Leaky-Bucket Shaper**: Smooths bursty arrivals into constant-rate egress with queue-delay tracking.
  **漏桶整形**：将突发请求平滑为恒定出口速率并追踪排队延迟。
- **GCRA (Generic Cell Rate Algorithm)**: Computes theoretical arrival time (`TAT`) and delay-variation tolerance conformance.
  **GCRA 通用信元速率算法**：计算理论到达时间（TAT）与抖动容忍度合规性。
- **Side-by-Side Comparison & Config Audit**: Compares allow/drop/delay/smoothness across all three algorithms and audits parameters.
  **横向对比与配置体检**：同负载对比三算法指标并检查突发与延迟配置风险。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_token_bucket` | Simulate Token-Bucket rate shaping over arrival timestamps (ms). |
| `simulate_leaky_bucket` | Simulate Leaky-Bucket constant-rate smoothing with queue delay stats. |
| `simulate_gcra` | Simulate Generic Cell Rate Algorithm (`TAT` / `dvt`) conformance. |
| `compare_shapers` | Compare Token-Bucket, Leaky-Bucket, and GCRA on one trace. |
| `audit_shaper_config` | Audit shaper settings for burst mismatches and delay risks. |

## CLI Usage / 命令行用法

```bash
python -m src.rate_shaper_token --list-tools
python -m src.rate_shaper_token --tool compare_shapers --args '{"arrivals_ms": [0, 10, 20, 30, 40, 500], "rate_per_sec": 5, "burst": 2}'
```

## Python API Example / Python 调用示例

```python
from src.rate_shaper_token import handle_tool

out = handle_tool("simulate_gcra", {"arrivals_ms": [0, 50, 100, 400], "emission_interval_ms": 200, "dvt_ms": 100})
print(out["ok"], out["result"]["allowed_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
