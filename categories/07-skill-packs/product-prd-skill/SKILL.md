---
name: product-prd-skill
description: Structured Product Requirements Document (PRD) skill for drafting goals, user stories, acceptance criteria, RICE feature prioritization, and edge-case checklists (EN/ZH).
---

# Product PRD & RICE Skill / 产品 PRD 与优先级技能包

## Purpose / 适用场景

Use this skill when turning rough feature requests into engineering-ready PRDs, ranking roadmap candidates with RICE scoring, or reviewing specifications for failure modes and edge cases before sprint kickoff.

用于将模糊需求整理为可研发落地的结构化 PRD、使用 RICE 模型排定版本优先级，以及在评审前补齐边界条件与异常场景核查清单。

## Workflow / 执行流程

1. **Draft PRD (`draft_prd`) / 起草结构化 PRD**: Define `problem`, `goals`, `non_goals`, measurable KPIs, user stories, Given/When/Then acceptance criteria, and key risks with mitigations.
2. **Prioritize Features (`prioritize_rice`) / RICE 优先级排序**: Score each initiative using `(Reach * Impact * Confidence) / Effort`, rank descending, assign `P0`/`P1`/`P2`/`Backlog` tiers, and flag low-confidence bets (`confidence < 0.6`).
3. **Generate Edge Cases (`generate_edge_cases`) / 生成边界用例清单**: Produce targeted test/design checks spanning permissions, empty/boundary inputs, concurrency, network timeouts, localization, audit/rollback, and mobile accessibility.

## RICE Scale Reference / RICE 评分口径

- **Reach**: Estimated users affected per quarter (`>= 0`).
- **Impact**: `0.25` (minimal), `0.5` (low), `1` (medium), `2` (high), `3` (massive).
- **Confidence**: `0.0 < c <= 1.0` (e.g., `0.5` low, `0.8` medium, `1.0` high).
- **Effort**: Person-months or story-effort (`> 0`).

## Input / Output Contract / 输入输出格式

- **Inputs**: JSON arguments to `draft_prd`, `prioritize_rice`, or `generate_edge_cases`.
- **Outputs**: Uniform envelope `{"ok": true, "result": {...}}` or `{"ok": false, "error": "..."}`.

## Guardrails / 合规红线

- Separate verified user evidence from assumptions; never invent baseline metrics.
- Include explicit `non_goals` to prevent silent scope creep.
- Always pair every critical user story with testable acceptance criteria and rollback thinking.
