# Cascade Timeout Budget Calculator (`superai-saga-timeout-calc`)

Pure-stdlib calculator for microservice call-tree deadline propagation, retry amplification, hedge cutoff sizing, and fan-out tail-latency risk.

纯标准库微服务调用树截止时间传播、重试放大效应、对冲请求截断时间与扇出尾延迟风险计算器。

## Features / 功能特性

- **Deadline Propagation / 截止时间传播**: Walks sequential and parallel call trees to compute remaining downstream budgets, network reserve overhead, and impossible child timeouts.
- **Retry Amplification / 重试放大计算**: Computes worst-case multiplicative request storms across chained retry hops and identifies overload risk tiers.
- **Hedge Cutoff Sizing / 对冲截断计算**: Recommends hedged-request trigger thresholds from latency quantiles and tracks added load ratio.
- **Fan-Out Tail Risk / 扇出尾延迟评估**: Estimates joint completion probability and effective tail failure probability across parallel RPC fan-outs.
- **Timeout Config Audit / 超时配置审计**: Detects child timeouts exceeding parent deadlines, missing jitter/backoff, and dangerous retry depth.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `propagate_deadlines` | Propagate root deadline across a nested call tree | 在嵌套调用树中传播根截止时间 |
| `calc_retry_amplification` | Compute multi-hop retry amplification factor | 计算多跳重试的流量放大倍数 |
| `recommend_hedge_cutoff` | Size hedged-request delay under load budget | 在负载预算下推荐对冲请求截断阈值 |
| `analyze_fanout_risk` | Calculate joint fan-out timeout failure probability | 计算并行扇出请求的超时失败概率 |
| `audit_timeout_tree` | Audit call tree for deadline and retry defects | 审计调用树中的超时与重试缺陷 |

## CLI Usage / 命令行用法

```text
python -m src.saga_timeout_calc --list-tools
python -m src.saga_timeout_calc --tool calc_retry_amplification --args '{"hops":[{"service":"gw","max_attempts":3},{"service":"ord","max_attempts":3}]}'
```

## Python API Example / Python 调用示例

```python
from saga_timeout_calc import handle_tool

res = handle_tool(
    "calc_retry_amplification",
    {"hops": [{"service": "gateway", "max_attempts": 3}, {"service": "orders", "max_attempts": 3}]},
)
print(res["result"]["worst_case_factor"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
