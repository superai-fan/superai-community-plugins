# Chaos Fault Schedule Planner / 混沌故障注入计划编排器

Pure-Python 3.12 stdlib deterministic fault-injection schedule generator, abort-trigger verifier, overlap detector, and resilience coverage scorer.
纯 Python 3.12 标准库确定性混沌故障注入计划生成器、中止保护校验、窗口冲突检测与弹性覆盖评分器。

- Homepage: <https://superai.fan/plugins/chaos-fault-sched>
- License: MIT

## Features / 核心功能

- **Seeded Fault Windows**: Generates reproducible `latency_spike`, `error_drop`, `partition`, and `cpu_throttle` windows within blast-radius caps.
  **可复现故障窗口**：按随机种子在爆炸半径上限内生成延迟、错误、分区与限流注入窗口。
- **Abort-Trigger Verification**: Checks every experiment for rollback/abort criteria and safe duration ceilings.
  **中止触发器校验**：检验每项实验是否配备自动中止与回滚条件。
- **Coverage & Blind-Spot Matrix**: Measures service and fault-type coverage percentages and surfaces untested gaps.
  **覆盖率与盲区分析**：统计服务与故障类型覆盖率并标出未演练盲区。
- **Collision & Safety Audit**: Flags overlapping injections breaching concurrency or blast-radius budgets.
  **冲突与安全审计**：拦截并发叠加超限或缺少安全护栏的演练计划。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_fault_schedule` | Generate deterministic seeded fault-injection windows under caps. |
| `verify_abort_triggers` | Validate abort/rollback triggers and duration bounds per window. |
| `compute_coverage_score` | Compute service and fault-type resilience coverage matrix. |
| `detect_fault_collisions` | Detect overlapping windows exceeding concurrency or blast caps. |
| `audit_chaos_plan` | Run a combined blast-radius, trigger, and coverage audit. |

## CLI Usage / 命令行用法

```bash
python -m src.chaos_fault_sched --list-tools
python -m src.chaos_fault_sched --tool generate_fault_schedule --args '{"targets": ["api", "db", "queue"], "horizon_sec": 3600, "seed": 42}'
```

## Python API Example / Python 调用示例

```python
from src.chaos_fault_sched import handle_tool

out = handle_tool("generate_fault_schedule", {"targets": ["auth", "billing"], "horizon_sec": 1800, "seed": 7})
print(out["ok"], out["result"]["window_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
