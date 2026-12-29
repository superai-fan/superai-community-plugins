# SLO Design Skill / SLI/SLO 设计技能包

Pure-Python 3.12 stdlib SRE SLI/SLO validator, error-budget calculator, multi-burn-rate alert generator, quality scorer, and Markdown spec renderer.
纯 Python 3.12 标准库实现的 SRE SLI/SLO 与错误预算设计技能包。

- Homepage: <https://superai.fan/plugins/slo-design-skill>
- License: MIT

## Features / 核心功能

- **SLO Spec Validation**: Validates user-journey SLIs (`availability`, `latency`, `freshness`, `correctness`), ratio definitions, target bounds, rolling windows, and owners.
  **SLO 规范校验**：检查分子/分母定义、目标值合理性（拦截 100% 反模式）与滚动窗口。
- **Error-Budget Calculator**: Computes allowed downtime minutes, remaining budget %, and observed burn-rate multiplier.
  **错误预算计算**：计算可用停机分钟数、剩余预算与燃尽率。
- **Multi-Burn-Rate Alerts**: Generates multi-window page/ticket thresholds (`14.4x`, `6x`, `3x`, `1x`) from the target SLO.
  **多窗口燃尽率告警**：自动推导快/中/慢燃尽率告警阈值。
- **Quality Scoring**: Scores SLO specification completeness and hygiene (0-100, Grade `A`-`D`).
  **SLO 质量评分**：输出完整度得分与改进建议。
- **Spec Markdown Export**: Renders a shareable SLI/SLO specification document.
  **规范文档导出**：生成规范 Markdown 设计文档。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_slo_spec` | Validate user-journey SLI, target, window, and playbook fields. |
| `compute_error_budget` | Compute error budget minutes, remaining %, and burn rate. |
| `build_burn_rate_alerts` | Generate multi-window multi-burn-rate alert thresholds. |
| `score_slo_quality` | Score overall SLO spec quality (0-100, Grade A-D). |
| `render_slo_spec` | Render a complete Markdown SLI/SLO specification document. |

## CLI Usage / 命令行用法

```bash
python -m src.slo_design_skill --list-tools
python -m src.slo_design_skill --tool compute_error_budget --args '{"target_pct": 99.9, "window_days": 30}'
```

## Python API Example / Python 调用示例

```python
from src.slo_design_skill import handle_tool

out = handle_tool("build_burn_rate_alerts", {"target_pct": 99.95, "window_days": 30})
print(out["ok"], len(out["result"]["rules"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
