# Incident Postmortem Skill / 事故复盘技能包

Pure-Python 3.12 stdlib SRE incident postmortem generator, metrics calculator, and blameless auditor.
纯 Python 3.12 标准库实现的无指责 SRE 事故复盘生成、指标计算与完整性审计技能包。

- Homepage: <https://superai.fan/plugins/incident-postmortem>
- License: MIT

## Features / 核心功能

- **Timeline Parsing**: Parses ISO-8601, `YYYY-MM-DD HH:MM`, and `HH:MM` event lines, sorts chronologically, and infers lifecycle milestones (`started`, `detected`, `acknowledged`, `mitigated`, `resolved`).
  **时间线解析**：支持多种时间格式自动解析、排序并识别关键里程碑。
- **SRE Metrics**: Computes `MTTD`, `MTTA`, `TTM`, `MTTR`, total duration, SLA breach flags, and severity target comparisons.
  **SRE 指标计算**：自动计算 MTTD/MTTA/TTM/MTTR 并与严重级别目标比对。
- **Blameless 5-Whys Scaffold**: Classifies systemic root-cause categories, detects blaming language with neutral rewrites, and builds a structured 5-Whys scaffold.
  **无指责 5-Whys 脚手架**：自动归类根因类别、检测指责性措辞并生成五问分析模板。
- **Action Item Audit**: Validates owner, priority (`P0`-`P3`), due date (`YYYY-MM-DD`), type, and overdue status.
  **改进项审计**：校验责任人、优先级、截止日期、改进类型与逾期状态。
- **Markdown Rendering & Scoring**: Scores report completeness (0-100, Grade `A`-`D`) and renders a clean postmortem Markdown report.
  **报告渲染与评分**：评估复盘完整度并生成规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_timeline` | Parse raw timestamped timeline lines into ordered events and milestones. |
| `compute_metrics` | Calculate MTTD, MTTA, TTM, MTTR, and SLA compliance for an incident. |
| `scaffold_five_whys` | Classify root-cause category, check blameless wording, and build 5-Whys scaffold. |
| `validate_action_items` | Validate owners, priorities, due dates, types, and overdue status of action items. |
| `render_postmortem` | Score completeness and render a clean blameless Markdown postmortem report. |

## CLI Usage / 命令行用法

```bash
python -m src.incident_postmortem --list-tools
python -m src.incident_postmortem --tool compute_metrics --args '{"severity": "SEV1", "milestones": {"started": "2026-12-01T10:00:00Z", "detected": "2026-12-01T10:05:00Z", "acknowledged": "2026-12-01T10:08:00Z", "mitigated": "2026-12-01T10:25:00Z", "resolved": "2026-12-01T10:40:00Z"}}'
```

## Python API Example / Python 调用示例

```python
from src.incident_postmortem import handle_tool

out = handle_tool(
    "validate_action_items",
    {
        "items": [
            {
                "title": "Add pre-deploy config schema check",
                "owner": "@platform-sre",
                "priority": "P1",
                "due_date": "2026-12-15",
                "type": "prevent",
            }
        ]
    },
)
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
