# Saga Compensation Simulator / 分布式 Saga 补偿模拟器

Pure-Python 3.12 stdlib distributed Saga orchestration, reverse compensation rollback, idempotency auditing, and failure-matrix simulator.
纯 Python 3.12 标准库分布式 Saga 编排、逆序补偿回滚、幂等性审计与故障矩阵模拟器。

- Homepage: <https://superai.fan/plugins/saga-compensate-sim>
- License: MIT

## Features / 核心功能

- **Deterministic Forward & Rollback Trace**: Executes forward steps sequentially, injects failures, and runs compensations strictly in reverse order while honoring pivot steps.
  **确定性正向与回滚推演**：按序执行正向步骤、注入故障并严格逆序补偿，支持枢轴步骤语义。
- **Idempotency & Safety Audit**: Flags missing compensation handlers, non-idempotent actions/compensations, and risky pivot placements.
  **幂等与安全性审计**：识别缺失补偿、非幂等操作与风险枢轴配置。
- **Rollback Plan Calculator**: Computes exact reverse compensation sequence and estimated rollback duration for any target failure step.
  **回滚计划计算**：针对任意失败步骤生成精确的逆序补偿清单与耗时预估。
- **All-Step Failure Matrix**: Sweeps failure injection across every step to compare outcomes, rollback counts, and worst-case elapsed time.
  **全步骤故障矩阵**：遍历每一步故障注入，对比最终状态、补偿步数与最坏耗时。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_saga` | Validate saga step definitions, pivot flags, and compensation handlers. |
| `simulate_saga` | Simulate forward execution and reverse compensation with failure injection. |
| `audit_idempotency` | Audit steps for idempotency keys, retry safety, and missing rollback handlers. |
| `compute_rollback_plan` | Compute reverse compensation plan and elapsed duration for a failing step. |
| `compare_failure_scenarios` | Run a full failure-injection sweep across all steps plus happy path. |

## CLI Usage / 命令行用法

```bash
python -m src.saga_compensate_sim --list-tools
python -m src.saga_compensate_sim --tool compute_rollback_plan --args '{"steps": [{"id": "reserve", "forward": "reserve_stock", "compensate": "release_stock", "duration_ms": 120}, {"id": "charge", "forward": "charge_card", "compensate": "refund_card", "duration_ms": 200}], "fail_at_step": "charge"}'
```

## Python API Example / Python 调用示例

```python
from src.saga_compensate_sim import handle_tool

steps = [
    {"id": "reserve", "forward": "reserve_inv", "compensate": "release_inv", "idempotent": True},
    {"id": "pay", "forward": "charge_card", "compensate": "refund_card", "idempotent": True},
]
out = handle_tool("simulate_saga", {"steps": steps, "fail_at_step": "pay"})
print(out["ok"], out["result"]["final_status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
