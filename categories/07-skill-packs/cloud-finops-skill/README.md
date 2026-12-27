# Cloud FinOps Review Skill / 云成本 FinOps 评审技能包

Pure-Python 3.12 stdlib cloud FinOps cost-optimization reviewer, tagging-hygiene auditor, savings calculator, and executive memo builder.
纯 Python 3.12 标准库实现的云成本 FinOps 优化评审技能包。

- Homepage: <https://superai.fan/plugins/cloud-finops-skill>
- License: MIT

## Features / 核心功能

- **Resource Waste Audit**: Detects idle assets, over-provisioned compute, egress spikes, and cold storage missing tiering policies.
  **资源浪费审计**：识别闲置、低利用率、高出口流量与未分层存储。
- **Savings Plan Calculator**: Estimates monthly/annualized savings and commitment-coverage ratios.
  **节省测算器**：测算月度与年度节省总额及承诺覆盖率。
- **Tagging Hygiene Scoring**: Evaluates cost-allocation tag completeness (`owner`, `service`, `cost_center`).
  **标签治理评分**：统计必需成本标签覆盖率。
- **Six-Lever Checklist**: Builds a structured FinOps review checklist.
  **六大抓手清单**：输出标准化成本评审检查表。
- **Executive Memo Export**: Generates a shareable Markdown FinOps review memo.
  **管理层备忘录导出**：输出规范 Markdown 降本报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_finops_resources` | Flag rightsizing, idle, egress, and storage-tiering waste. |
| `calculate_savings_plan` | Project monthly/annual savings across levers and commitments. |
| `check_tagging_hygiene` | Score required cost-allocation tag coverage across resources. |
| `build_finops_checklist` | Generate a structured six-lever FinOps review checklist. |
| `render_finops_memo` | Render a Markdown executive FinOps optimization memo. |

## CLI Usage / 命令行用法

```bash
python -m src.cloud_finops_skill --list-tools
python -m src.cloud_finops_skill --tool build_finops_checklist --args '{}'
```

## Python API Example / Python 调用示例

```python
from src.cloud_finops_skill import handle_tool

out = handle_tool("calculate_savings_plan", {"total_monthly_spend": 10000, "commitment_coverage_pct": 40, "target_coverage_pct": 70})
print(out["ok"], out["result"]["annual_savings"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
