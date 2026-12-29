# Bilingual JD Skill-Gap & Keyword Matcher / 双语岗位需求与能力匹配度分析器

**Plugin ID:** `superai-resume-jd-matcher`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library resume-to-job-description matcher supporting bilingual EN/ZH synonym normalization: extracts canonical skill tags from text, evaluates must-have vs nice-to-have requirement coverage with weighted scoring, builds prioritized skill-gap study checklists, and renders concise bilingual Markdown evaluation reports.

纯 Python 3.12 标准库实现的中英文简历与岗位需求（JD）匹配度分析器，支持双语同义词归一化技能抽取、按必备/加分项加权计算匹配得分、输出优先级技能缺口学习清单，以及渲染简洁的双语 Markdown 评估报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_skills` | Extract canonical skills from EN/ZH text using bilingual synonym maps. | 使用双语同义词库从文本中提取归一化技能标签。 |
| `match_resume_to_jd` | Score resume skills against must-have and nice-to-have JD requirements. | 对照必备与加分项要求计算简历匹配度得分与缺口。 |
| `build_gap_study_plan` | Generate a prioritized study checklist for missing skills. | 为缺失技能生成按优先级排序的补齐学习清单。 |
| `render_match_report_markdown` | Render a bilingual match analysis report and gap checklist in Markdown. | 输出包含得分、匹配项与学习清单的双语 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.resume_jd_matcher --list-tools

python -m src.resume_jd_matcher --tool match_resume_to_jd --args '{"resume_text":"Python, PostgreSQL, Docker","must_have":["Python","Kubernetes"],"nice_to_have":["Redis"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
