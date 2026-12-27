# On-Call Escalation Simulator / 值班升级路径与覆盖模拟

Pure-Python 3.12 stdlib simulator for layered on-call escalation policies, 24x7 coverage gaps, SPOF hours, alert fatigue, and balanced rotations.
纯 Python 3.12 标准库值班升级策略、7x24 覆盖缺口、单点风险时段、告警疲劳度与均衡轮换排班模拟工具。

- Homepage: <https://superai.fan/plugins/escalation-path-sim>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **24x7 Coverage & SPOF Analysis**: Evaluates layered shifts, repeating rotations, and overrides hour-by-hour to identify coverage gaps and single-point-of-failure hours.
  **7x24 覆盖与单点风险分析**：按小时模拟多层班次、循环轮换与顶班覆盖，识别无人值守缺口和单人兜底风险时段。
- **Escalation Tree Simulation**: Walks escalation layers with per-layer ack timeouts, emits page timelines, and detects unacknowledged breaches.
  **升级树推演**：沿升级层级模拟告警派发时间线，检测无人响应超时违约。
- **Alert-Fatigue Load Metrics**: Tracks page volume, off-hours share, and dispersion (CV) per responder to prevent burnout.
  **告警疲劳度评估**：统计各值班人员收到的告警次数、非工作时段占比与负载离散度。
- **Timezone Resolution & Rotation Balancing**: Uses stdlib `zoneinfo` for local display and generates balanced round-robin rotation plans with weekend equity.
  **时区换算与轮换均衡**：内置时区转换并生成兼顾周末公平性的轮换排班草案。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_coverage` | Compute 24x7 coverage gaps, SPOF hours, and redundancy across escalation layers. |
| `simulate_escalation` | Trace an alert through layered escalation timeouts until ack or breach. |
| `measure_alert_fatigue` | Measure page counts, off-hours load, and fairness imbalance per responder. |
| `resolve_oncall_at` | Resolve active responders across all layers at a specific timestamp/timezone. |
| `balance_rotation` | Generate a balanced round-robin rotation schedule across team members. |

## CLI Usage / 命令行用法

```bash
python -m src.escalation_path_sim --list-tools
python -m src.escalation_path_sim --tool balance_rotation --args '{"members": ["alice", "bob", "carol"], "window_days": 21, "shift_days": 7}'
```

## Python API Example / Python 调用示例

```python
from src.escalation_path_sim import handle_tool

out = handle_tool("balance_rotation", {"members": ["alice", "bob", "carol"], "window_days": 21, "shift_days": 7})
print(out["ok"], out["result"]["shift_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
