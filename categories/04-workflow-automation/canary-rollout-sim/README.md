# Canary Rollout Guardrail Simulator / 金丝雀发布门控模拟器

Pure-Python 3.12 stdlib progressive canary release guardrail evaluator with statistical error-rate z-tests, latency delta gates, promote/hold/rollback state machines, and exposure-risk math.
纯 Python 3.12 标准库渐进式金丝雀发布门控模拟器，支持错误率双比例 Z 检验、延迟增量门控、晋级/保持/回滚状态机及暴露风险评估。

- Homepage: <https://superai.fan/plugins/canary-rollout-sim>
- License: MIT

## Features / 核心功能

- **Statistical Guardrail Gates**: Compares canary vs baseline error rates via two-proportion z-test and p95 latency relative delta with minimum sample enforcement.
  **统计门控判定**：采用双比例 Z 检验与 P95 延迟增量阈值并强制最小样本量校验。
- **Rollout State Machine**: Drives `promote`, `hold`, `complete`, and `rollback` transitions across custom traffic step ramps.
  **发布状态机**：支持自定义流量阶梯并确定性输出晋级、观察、完成或回滚决策。
- **Multi-Stage Trace Simulation**: Replays time-series canary snapshots and measures cumulative affected requests.
  **全过程推演**：回放多周期金丝雀指标序列并统计累计受影响请求数。
- **Exposure Risk & Policy Audit**: Quantifies blast-radius error exposure and flags risky step jumps or missing rollback rules.
  **暴露风险与策略体检**：量化发布爆炸半径并检查阶梯跳变与缺失回滚门限。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_canary_metrics` | Compare canary vs baseline error rates and p95 latency against gates. |
| `step_rollout_machine` | Compute next rollout action (`promote`/`hold`/`rollback`/`complete`). |
| `simulate_rollout_trace` | Replay a series of metric snapshots through the rollout state machine. |
| `compute_exposure_risk` | Calculate traffic exposure and extra errors across rollout stages. |
| `audit_canary_policy` | Audit step progression, sample floors, and guardrail completeness. |

## CLI Usage / 命令行用法

```bash
python -m src.canary_rollout_sim --list-tools
python -m src.canary_rollout_sim --tool evaluate_canary_metrics --args '{"baseline": {"requests": 1000, "errors": 10, "p95_ms": 120}, "canary": {"requests": 1000, "errors": 35, "p95_ms": 150}}'
```

## Python API Example / Python 调用示例

```python
from src.canary_rollout_sim import handle_tool

out = handle_tool(
    "evaluate_canary_metrics",
    {
        "baseline": {"requests": 2000, "errors": 10, "p95_ms": 100},
        "canary": {"requests": 2000, "errors": 12, "p95_ms": 105},
    },
)
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
