# Runbook & SOP Completeness Auditor / 运维手册与 SOP 规范质检器

**Plugin ID:** `superai-sop-runbook-lint`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library auditor for Markdown runbooks and Standard Operating Procedures (SOPs): checks required operational sections (prerequisites, steps, verification, rollback, escalation/owner), flags stale review dates, validates internal heading anchors and risky command patterns, extracts executable step checklists as JSON, and renders a concise readiness summary report.

纯 Python 3.12 标准库实现的运维手册与 SOP 质检工具，检查前置条件、执行步骤、验证核查、回滚方案、升级联系人等必填章节，校验文档复审日期是否过期及内部锚点有效性，并可提取可执行 JSON 检查清单与输出就绪度报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_runbook` | Score runbook completeness, section coverage, review freshness, and risky steps. | 评估运维手册完整性、必填章节、复审新鲜度与高风险步骤。 |
| `check_runbook_anchors` | Verify internal `#anchor` links against Markdown heading slugs. | 校验手册内部 `#anchor` 锚点链接是否匹配标题 slug。 |
| `extract_sop_checklist` | Extract structured executable checklist items grouped by phase as JSON. | 按阶段提取结构化可执行检查项并导出 JSON。 |
| `render_readiness_markdown` | Produce a compact Markdown QA sign-off summary for a runbook audit. | 生成运维手册审核签收用的精简 Markdown 就绪度报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.sop_runbook_lint --list-tools

python -m src.sop_runbook_lint --tool audit_runbook --args '{"markdown":"---\nowner: sre\nlast_reviewed: 2026-12-01\n---\n## Prerequisites\n- Access\n## Steps\n1. Restart\n## Verification\nCheck health.\n## Rollback\nRevert tag."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
