# WCAG Accessibility Review Skill / 无障碍 WCAG 评审技能包

Pure-Python 3.12 stdlib WCAG 2.2 AA/AAA product and engineering review toolkit covering checklists, luminance contrast checks, compliance scoring, and remediation plans.
纯 Python 3.12 标准库实现的 WCAG 2.2 AA/AAA 无障碍评审与整改技能包。

- Homepage: <https://superai.fan/plugins/accessibility-skill>
- License: MIT

## Features / 核心功能

- **WCAG 2.2 Checklists**: Generates AA or AAA checklists across keyboard, focus, semantics, contrast, motion, and reflow.
  **WCAG 2.2 评审清单**：支持 AA 与 AAA 双级别六大域检查表。
- **Exact Contrast Calculator**: Computes sRGB relative luminance and contrast ratios (`4.5:1`, `3:1`, `7:1`).
  **精准对比度计算**：输出普通文本、大字号与 UI 组件合规状态。
- **Compliance Scoring**: Aggregates `pass`/`partial`/`missing`/`na` states into weighted domain scores (`A`-`D`).
  **合规得分评估**：按六大域统计完成度并标出阻塞项。
- **Remediation Planner**: Prioritizes defects (`blocker`/`serious`/`moderate`/`minor`) with owners and sprint waves.
  **整改计划生成**：按严重级别排序修复优先级。
- **Markdown Report Export**: Exports a clean accessibility review report.
  **报告导出**：生成规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_wcag_checklist` | Build a WCAG 2.2 AA or AAA review checklist. |
| `check_contrast_ratio` | Compute WCAG relative luminance and contrast ratio for hex colors. |
| `audit_wcag_compliance` | Score checklist evaluations across all six accessibility domains. |
| `build_remediation_plan` | Prioritize accessibility defects into remediation waves. |
| `render_a11y_report` | Render a Markdown WCAG accessibility audit report. |

## CLI Usage / 命令行用法

```bash
python -m src.accessibility_skill --list-tools
python -m src.accessibility_skill --tool check_contrast_ratio --args '{"fg": "#0f172a", "bg": "#ffffff"}'
```

## Python API Example / Python 调用示例

```python
from src.accessibility_skill import handle_tool

out = handle_tool("build_wcag_checklist", {"level": "AA"})
print(out["ok"], out["result"]["total_items"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
