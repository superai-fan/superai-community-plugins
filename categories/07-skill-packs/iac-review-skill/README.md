# IaC PR Review Skill / IaC 变更评审技能包

Pure-Python 3.12 stdlib Infrastructure-as-Code PR review toolkit covering blast radius, state drift, module/image pinning, encryption/backup hygiene, and sign-off checklists.
纯 Python 3.12 标准库实现的基础设施即代码（IaC）PR 评审与签核技能包。

- Homepage: <https://superai.fan/plugins/iac-review-skill>
- License: MIT

## Features / 核心功能

- **Blast-Radius Scoring**: Quantifies adds/changes/destroys/replaces by environment (`dev`/`staging`/`prod`).
  **爆炸半径评估**：按变更动作与环境等级量化影响范围。
- **Immutable Pin Audit**: Flags `:latest`, `main`, `master`, or unpinned module/provider/image references.
  **不可变版本锁定检查**：识别浮动分支与未锁定依赖。
- **Plan Hygiene Audit**: Checks state drift, encryption, backup, tagging, and rollback documentation.
  **执行计划卫生审计**：一站式核验关键安全与可靠性字段。
- **Tiered Checklists**: Generates review checklists tailored to `dev`, `staging`, or `prod`.
  **分级评审清单**：按环境输出针对性核验表。
- **Sign-Off Report Export**: Renders a clean Markdown IaC PR sign-off report.
  **签核报告导出**：生成规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_iac_plan` | Audit an IaC plan summary for drift, pins, encryption, backup, and rollback. |
| `audit_module_pins` | Flag floating branches or unpinned IaC module/image refs. |
| `compute_iac_blast_radius` | Compute change blast radius from adds/changes/destroys/replaces. |
| `build_iac_checklist` | Generate an environment-scaled IaC PR review checklist. |
| `render_iac_signoff` | Render a Markdown IaC PR sign-off report. |

## CLI Usage / 命令行用法

```bash
python -m src.iac_review_skill --list-tools
python -m src.iac_review_skill --tool compute_iac_blast_radius --args '{"environment": "prod", "destroys": 1}'
```

## Python API Example / Python 调用示例

```python
from src.iac_review_skill import handle_tool

out = handle_tool("audit_module_pins", {"modules": [{"name": "db", "ref": "main"}]})
print(out["ok"], len(out["result"]["unpinned"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
