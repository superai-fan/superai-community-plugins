# Chaos Game-Day Skill / 混沌演练技能包

Pure-Python 3.12 stdlib resilience and chaos game-day planner, safety-gate validator, post-drill scorer, and Markdown sheet builder.
纯 Python 3.12 标准库实现的韧性与混沌演练规划、安全门禁校验、演练评分与手册导出技能包。

- Homepage: <https://superai.fan/plugins/chaos-drill-skill>
- License: MIT

## Features / 核心功能

- **Fault Scenario Library**: Provides safe templates for latency injection, dependency blackhole, instance termination, DNS delay, CPU saturation, and queue backlog drills.
  **故障场景模板**：内置六类常见韧性演练场景与观测指标建议。
- **Game-Day Planning**: Builds structured plans with steady-state hypotheses, blast-radius limits, abort triggers, and roles.
  **演练方案生成**：自动补全稳态假设、爆炸半径、中止条件与角色分工。
- **Safety Gate Validation**: Blocks drills lacking hypotheses, abort triggers, kill switches, peak-window exclusion, or tight blast-radius bounds.
  **安全门禁校验**：拦截缺少安全防护条件的演练计划。
- **Post-Drill Scoring**: Evaluates resilience score (`A`-`D`) from hypothesis outcome, detection/recovery latency, and surprises found.
  **演练结果评分**：量化系统韧性得分并生成改进结论。
- **Markdown Sheet Export**: Renders an execution-ready game-day sheet.
  **演练手册导出**：输出规范 Markdown 演练与复盘卡。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `list_fault_scenarios` | List curated fault scenarios with safe environment defaults. |
| `create_gameday_plan` | Build a game-day plan and run safety gate validation. |
| `validate_safety_gates` | Validate mandatory chaos drill safety gates. |
| `score_drill_result` | Score post-drill resilience from detection/recovery metrics. |
| `render_gameday_sheet` | Render a Markdown game-day sheet and optional scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.chaos_drill_skill --list-tools
python -m src.chaos_drill_skill --tool list_fault_scenarios --args '{"environment": "staging"}'
```

## Python API Example / Python 调用示例

```python
from src.chaos_drill_skill import handle_tool

out = handle_tool("score_drill_result", {"steady_state_held": True, "detect_minutes": 2, "recover_minutes": 3})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
