---
name: exam-resume-skill
description: Civil-service, study-abroad, and job-resume coach supporting STAR bullet rewriting, balanced study schedule planning, essay rubric scoring, and keyword matching (EN/ZH).
---

# Exam & Resume Coach Skill / 备考与简历辅导技能包

## Purpose / 适用场景

Use this skill for job-search resume optimization, civil-service exam preparation (行测/申论/面试), and study-abroad application coaching (SoP/essays/CV).

用于求职简历优化、公务员考试备考规划（行测/申论/面试）以及留学申请文书与个人陈述辅导。

## Workflow / 执行流程

1. **Rewrite Resume Bullets (`rewrite_star_bullet`) / STAR 法则改写**: Convert duty-based bullets into Situation, Task, Action, and measurable Result. Replace weak verbs (e.g., "responsible for" / "负责") with concrete action verbs and verified numbers.
2. **Plan Study Schedule (`plan_study_schedule`) / 生成备考计划**: Distribute weekly or multi-day study hours by subject weight, reserve review blocks for spaced repetition, and insert mock checkpoint slots.
3. **Score Essays (`score_essay_rubric`) / 作文与申论评分**: Evaluate drafts across thesis, structure, evidence, language, and target word count (0–100 scale) and iterate on the lowest-scoring dimension first.
4. **Match Keywords (`match_keywords`) / 岗位与项目关键词匹配**: Compare a resume or SoP against target job/program requirements to identify missing must-have skills and suggest authentic placement.

## Essay Rubric / 作文评分维度 (0–100)

| Dimension | Max | Focus |
| --- | ---: | --- |
| Word Count | 20 | Meets target range without drastic under/overflow |
| Thesis & Opening | 20 | Clear central claim or position in opening section |
| Structure & Flow | 25 | Logical paragraph count and transition signposts |
| Evidence & Specificity | 20 | Concrete examples, numbers, or case references |
| Language & Variety | 15 | Concise, non-repetitive vocabulary and clarity |

## Input / Output Contract / 输入输出格式

- **Inputs**: JSON arguments to `rewrite_star_bullet`, `plan_study_schedule`, `score_essay_rubric`, or `match_keywords`.
- **Outputs**: Uniform envelope `{"ok": true, "result": {...}}` or `{"ok": false, "error": "..."}`.

## Guardrails / 合规红线

- Never invent degrees, GPAs, employment dates, test scores, or fabricated metrics.
- Mark placeholder numbers like `[X%]` explicitly when asking the user to supply real outcomes.
- Respect personal privacy; process resumes and essays strictly offline.
