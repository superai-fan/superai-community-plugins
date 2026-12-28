# Pager Fatigue & Noise Analyzer / 告警噪声与值班疲劳分析器

Pure-Python 3.12 stdlib analyzer for alerting noise, duplicate storms, flapping rules, off-hours interrupts, and tuning impact simulations.
纯 Python 3.12 标准库告警噪声、重复风暴、抖动规则、非工作时段打扰分析及降噪收益仿真工具。

- Homepage: <https://superai.fan/plugins/pager-fatigue-calc>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Noise & Fatigue Metrics**: Computes duplicate-storm ratio, actionable percentage, off-hours interrupts, and a 0-100 fatigue score.
  **噪声与疲劳指标**：统计重复告警风暴占比、可行动率、非工作时段打扰及综合疲劳评分。
- **Flapping Rule Detection**: Spots rules rapidly oscillating between `firing` and `resolved` states.
  **抖动规则检测**：识别短时间频繁在触发与恢复间切换的不稳定规则。
- **Tuning Recommendations**: Ranks highest-noise rules and recommends `mute`, `raise_threshold`, `add_for_duration`, or `keep`.
  **调优建议排序**：按噪声分值排序并给出静音、提高阈值或增加持续窗口建议。
- **What-If Impact Simulation**: Estimates page-volume reduction after muting selected rules and widening dedupe windows.
  **降噪收益仿真**：量化静音与去重调整后的告警量下降比例。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_alert_noise` | Compute duplicate-storm ratio, actionable %, off-hours %, and fatigue score. |
| `detect_flapping_rules` | Identify rules oscillating rapidly between firing and resolved states. |
| `rank_noisy_alerts` | Rank alert rules by noise impact with tune/mute recommendations. |
| `simulate_tuning_impact` | Estimate alert volume savings from muting rules and dedupe windows. |
| `render_fatigue_markdown` | Render a Markdown on-call paging-fatigue summary report. |

## CLI Usage / 命令行用法

```bash
python -m src.pager_fatigue_calc --list-tools
python -m src.pager_fatigue_calc --tool analyze_alert_noise --args '{"alerts": [{"rule": "cpu_high", "timestamp": "2026-12-26T23:00:00Z", "actionable": false}]}'
```

## Python API Example / Python 调用示例

```python
from src.pager_fatigue_calc import handle_tool

out = handle_tool("analyze_alert_noise", {"alerts": [{"rule": "cpu_high", "timestamp": "2026-12-26T23:00:00Z", "actionable": False}]})
print(out["ok"], out["result"]["fatigue_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
