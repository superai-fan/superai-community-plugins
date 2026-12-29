# Executive Presentation Storyline & Arc QA / 高管汇报 PPT 逻辑主线与页数质检器

**Plugin ID:** `superai-slides-outline-qa`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library storyline auditor for executive presentations: checks slide outlines against SCQA (`Situation`, `Complication`, `Question`, `Answer`) and Pyramid principles, flags vague topic-only titles lacking a clear takeaway, audits bullet density and missing decision asks, checks time-per-slide pacing budgets, and generates tailored deck skeletons.

纯 Python 3.12 标准库实现的高管汇报大纲质检工具，基于 SCQA 与金字塔原理核查逻辑主线闭环、识别缺乏结论的空泛标题、审计要点密度与缺失决策诉求、检查单页时长配比，并支持生成多场景汇报大纲模板。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_slide_outline` | Audit SCQA arc, action titles, bullet density, and executive ask presence. | 审计 SCQA 叙事闭环、结论式标题、要点密度与决策诉求。 |
| `check_pacing_budget` | Compare allocated slide minutes against target talk duration. | 校验每页时长分配与总时长预算，标记过快或过慢页面。 |
| `generate_scqa_outline` | Generate a structured outline template for board/pitch/incident decks. | 生成适用于董事会汇报、产品路演或故障复盘的标准大纲。 |
| `render_outline_review_markdown` | Render the storyline QA scorecard and fixes as Markdown. | 将大纲质检评分卡与修改建议渲染为 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.slides_outline_qa --list-tools

python -m src.slides_outline_qa --tool generate_scqa_outline --args '{"preset":"board_update","target_minutes":15}'
```

## Testing / 测试

```bash
python -m pytest -q
```
