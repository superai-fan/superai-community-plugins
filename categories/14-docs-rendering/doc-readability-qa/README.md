# Bilingual Tech-Doc Readability & Style QA / 中英技术文档可读性与风格质检器

**Plugin ID:** `superai-doc-readability-qa`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library readability and style analyzer for bilingual English and Chinese technical documentation: computes Flesch Reading Ease, Flesch-Kincaid Grade Level, and CJK sentence-length variance; detects passive voice, jargon/filler density, unlabeled code fences, heading-level jumps, and dense paragraphs; and produces scored QA reports in JSON or Markdown.

纯 Python 3.12 标准库实现的中英文技术文档可读性与风格质检工具，计算 Flesch 可读性、FK 年级指数与中文句长分布/方差，检测被动语态、行话/冗词密度、未标注语言的代码块、标题跳级与过长段落，并输出评分报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_readability_metrics` | Compute Flesch/FK scores for EN and sentence-length variance for CJK. | 计算英文 Flesch/FK 可读性指标及中文句长均值与方差。 |
| `lint_tech_doc_style` | Check passive voice, jargon, unlabeled code fences, and heading jumps. | 检查被动语态、行话密度、无语言代码块与标题跳级。 |
| `score_doc_quality` | Return a 0–100 composite quality score, grade, and top recommendations. | 综合可读性与风格检查输出 0–100 质量评分与改进建议。 |
| `render_qa_report_markdown` | Render a concise Markdown readability and style QA report. | 生成精简的中英文技术文档可读性质检 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.doc_readability_qa --list-tools

python -m src.doc_readability_qa --tool score_doc_quality --args '{"markdown":"# Guide\nShort sentences keep docs clear. Users finish tasks faster."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
