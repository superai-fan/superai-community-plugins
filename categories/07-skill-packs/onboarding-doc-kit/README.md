# Onboarding Guide Skill Kit / 入职与上手指南技能包

Pure-Python 3.12 stdlib bilingual developer/user onboarding guide scaffolder, completeness auditor, milestone validator, and glossary builder.
纯 Python 3.12 标准库实现的双语入职与上手指南生成、审计、里程碑校验与术语表构建技能包。

- Homepage: <https://superai.fan/plugins/onboarding-doc-kit>
- License: MIT

## Features / 核心功能

- **Bilingual Guide Scaffolding**: Generates EN/ZH guides with prerequisites, setup checks, Day-1/Week-1/Day-30 milestones, glossary, and troubleshooting.
  **双语指南生成**：一键生成完整的中英文上手指南骨架。
- **Completeness Auditing**: Checks required sections, code-fence language tags, and TBD/TODO placeholders with a 0-100 score (`A`-`D`).
  **完整度审计**：评估现有上手指南缺失章节与占位符。
- **Milestone Validation**: Verifies every onboarding milestone includes a stage, deliverable, verification check, and buddy/owner.
  **里程碑校验**：确保阶段目标可验收、有负责人。
- **Glossary Builder**: Deduplicates, sorts, and flags incomplete EN/ZH term definitions.
  **双语术语表**：去重排序并检查缺失翻译。
- **Setup Checklists**: Renders local environment self-check Markdown tables.
  **环境自检表**：导出清晰的前置依赖检查清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `scaffold_onboarding_doc` | Generate a complete bilingual onboarding Markdown guide. |
| `audit_onboarding_doc` | Audit an onboarding guide for required sections and completeness. |
| `validate_milestones` | Validate day-1/week-1/day-30 milestones for ownership and checks. |
| `build_glossary_table` | Build a sorted bilingual glossary Markdown table. |
| `render_setup_checklist` | Render a local setup verification checklist table. |

## CLI Usage / 命令行用法

```bash
python -m src.onboarding_doc_kit --list-tools
python -m src.onboarding_doc_kit --tool scaffold_onboarding_doc --args '{"project": "Demo Service"}'
```

## Python API Example / Python 调用示例

```python
from src.onboarding_doc_kit import handle_tool

out = handle_tool("validate_milestones", {"milestones": [{"stage": "day1", "title": "Run tests", "verify": "pytest passes", "owner": "@buddy"}]})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
