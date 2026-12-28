---
name: onboarding-doc-kit
description: Developer and user onboarding guide scaffolder and auditor: validate prerequisites, day-1 and week-1 milestones, local setup checks, glossary, and troubleshooting; score completeness and emit bilingual onboarding docs. / 开发者与用户上手指南生成与审计技能包。
---

# Onboarding Guide Skill Kit / 入职与上手指南技能包

Use this skill to create, audit, or refresh **developer/user onboarding guides** so new contributors reach their first meaningful win quickly.
在创建、审计或更新**开发者/用户上手指南（Onboarding Guide）**时使用本技能。

## Core Principles / 核心原则

1. **First Win on Day 1 / 首日达成小成果**: Verify local setup and run one real test/task before assigning deep reading.
2. **Explicit Prerequisites / 前置依赖清晰**: List exact runtime versions, accounts, and permissions needed up front.
3. **Structured Milestones / 分阶段里程碑**: Group onboarding into `day1` (environment + first run), `week1` (first PR/workflow), and `day30` (independent ownership).
4. **Self-Service Troubleshooting / 自助排障**: Document the top recurring setup errors alongside concrete fixes and glossary definitions.

## Recommended Workflow / 推荐工作流

1. **Scaffold Bilingual Guide (`scaffold_onboarding_doc`)**: Create a complete EN/ZH guide with prerequisites, setup checks, milestones, glossary, and troubleshooting.
2. **Audit Completeness (`audit_onboarding_doc`)**: Score an existing onboarding Markdown doc (0-100, Grade `A`-`D`) and list missing sections or TBD placeholders.
3. **Validate Milestones (`validate_milestones`)**: Confirm every milestone has a concrete outcome, verification check, owner/buddy, and realistic hour estimate.
4. **Build Glossary (`build_glossary_table`)**: Deduplicate, sort, and check bilingual completeness of team/project terms.
5. **Emit Setup Checklist (`render_setup_checklist`)**: Render a clean local verification checklist from prerequisite checks.

## Example / 示例

```python
from src.onboarding_doc_kit import handle_tool

doc = handle_tool(
    "scaffold_onboarding_doc",
    {
        "project": "SuperAI Plugin Hub",
        "prerequisites": [{"tool": "Python", "version": "3.12+", "check": "python --version"}],
        "glossary": [{"term": "MCP", "en": "Model Context Protocol", "zh": "模型上下文协议"}],
    },
)
print(doc["ok"], doc["result"]["audit"]["grade"])
```
