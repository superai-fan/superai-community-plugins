# Engineering Design Doc & RFC Quality Scorer / 技术方案与设计文档完整度评分器

**Plugin ID:** `superai-tech-spec-scorer`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library evaluator for engineering design docs and RFCs: scores documents across 8 weighted sections (`context`, `goals`, `non_goals`, `architecture`, `alternatives`, `security`, `rollout_rollback`, `observability`) for both presence and substantive detail, detects missing diagrams/risks/metrics, diffs two revisions, and generates tailored bilingual Markdown spec templates.

纯 Python 3.12 标准库实现的技术方案与 RFC 完整度评分工具，按 8 个加权维度（背景、目标、非目标、架构设计、备选方案、安全隐私、发布与回滚、可观测性）检查覆盖与深度，输出评审缺口清单、修订前后得分对比以及多场景双语方案模板。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_tech_spec` | Score an engineering design doc against an 8-dimension weighted rubric. | 按 8 维度加权量表为技术方案或 RFC 打分并列出缺口项。 |
| `compare_spec_revisions` | Compare baseline and revised design docs for score deltas and closed gaps. | 对比修订前后两版方案的得分变化、已关闭缺口与回退项。 |
| `generate_spec_template` | Generate a Markdown design-doc template for standard/lightweight/security profiles. | 按标准、轻量或安全关键型生成可填写的技术方案模板。 |
| `render_scorecard_markdown` | Render the evaluation scorecard and action items as Markdown. | 将评审评分卡与整改行动项渲染为精简 Markdown。 |

## CLI Usage / 命令行用法

```bash
python -m src.tech_spec_scorer --list-tools

python -m src.tech_spec_scorer --tool generate_spec_template --args '{"profile":"lightweight","title":"Cache Redesign"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
