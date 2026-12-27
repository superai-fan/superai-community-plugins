# Capacity Planning Skill Kit / 容量规划技能包

Pure-Python 3.12 stdlib traffic and storage capacity planning toolkit with growth forecasting, N+1 redundancy headroom math, exhaustion date detection, and memo rendering.
纯 Python 3.12 标准库实现的流量与存储容量规划技能包。

- Homepage: <https://superai.fan/plugins/capacity-plan-kit>
- License: MIT

## Features / 核心功能

- **Linear & Compound Forecasting**: Generates monthly QPS, storage, or bandwidth projections with cumulative multipliers.
  **线性与复合增长预测**：支持多周期资源需求预测。
- **N+1 / N+K Redundancy Math**: Computes effective surviving capacity, utilization %, and recommended node counts.
  **N+1 冗余余量计算**：确保单节点或多节点故障时仍留有安全水位。
- **Exhaustion Date Estimation**: Pinpoints warning (80%) and full saturation (100%) dates.
  **耗尽日期预警**：输出具体预警与饱和时间点。
- **Scenario Comparison**: Compares `baseline`, `expected`, and `surge` assumptions side by side.
  **多场景压力对比**：对比保守、预期与激增三档增长路径。
- **Markdown Memo Export**: Produces a clear capacity planning memo ready for review.
  **容量备忘录导出**：输出规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `forecast_growth` | Project resource usage over months under linear or compound growth. |
| `compute_redundancy_headroom` | Compute N+K surviving capacity, headroom, and recommended nodes. |
| `estimate_exhaustion` | Estimate warning and exhaustion dates for a capacity limit. |
| `compare_scenarios` | Compare baseline, expected, and surge scenarios against capacity. |
| `render_capacity_memo` | Render a Markdown capacity planning memo. |

## CLI Usage / 命令行用法

```bash
python -m src.capacity_plan_kit --list-tools
python -m src.capacity_plan_kit --tool compute_redundancy_headroom --args '{"nodes": 4, "capacity_per_node": 250, "peak_load": 600}'
```

## Python API Example / Python 调用示例

```python
from src.capacity_plan_kit import handle_tool

out = handle_tool("forecast_growth", {"current": 1000, "monthly_growth_pct": 10, "months": 6, "model": "compound"})
print(out["ok"], out["result"]["final_value"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
