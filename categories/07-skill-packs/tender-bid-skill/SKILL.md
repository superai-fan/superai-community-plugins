---
name: tender-bid-skill
description: Structured tender and RFP bid assistant for requirement extraction, scoring-matrix checklist generation, bid outline drafting, and responsiveness verification (EN/ZH).
---

# Tender & Bid Proposal Skill / 招投标应标分析技能包

## Purpose / 适用场景

Use this skill to decompose tender documents (招标文件 / RFP), surface disqualification triggers (`★` / mandatory clauses), organize weighted scoring criteria, draft compliant bid outlines, and run pre-submission responsiveness checks.

用于拆解招标文件或 RFP，识别废标/强制性条款（如 `★`、`必须`、`shall`），梳理加权评分标准，生成标书响应大纲，并在封标前完成响应性偏离核查。

## Workflow / 执行流程

1. **Extract Requirements (`extract_requirements`) / 提取招标条款**: Split the RFP text into atomic clauses labeled `mandatory`, `scored`, `qualification`, `timeline`, or `budget`.
2. **Build Scoring Matrix (`build_scoring_matrix`) / 构建评分矩阵**: Confirm criterion weights sum to `100` (warn if mismatched) and attach concrete evidence prompts for every scored line item.
3. **Draft Bid Outline (`draft_bid_outline`) / 起草标书大纲**: Create a numbered response structure mapping every requirement ID to a dedicated proposal chapter.
4. **Verify Responsiveness (`check_responsiveness`) / 响应性核验**: Cross-check draft proposal text against all extracted requirements. Resolve every missing `mandatory` item before final submission.

## Responsiveness Checklist / 封标前响应核查表

- Are all `mandatory` (`★` / `必须` / `must` / `shall`) clauses explicitly addressed with proof?
- Do evaluation weights in the scoring matrix total 100 points?
- Are qualification certificates, validity dates, and submission deadlines verified?
- Does the outline preserve clear cross-reference IDs (`REQ-001`, `REQ-002`, ...)?

## Input / Output Contract / 输入输出格式

- **Inputs**: JSON arguments passed to `extract_requirements`, `build_scoring_matrix`, `draft_bid_outline`, or `check_responsiveness`.
- **Outputs**: Uniform envelope `{"ok": true, "result": {...}}` or `{"ok": false, "error": "..."}`.

## Guardrails / 合规红线

- Never fabricate licenses, ISO certificates, financial audits, or past performance references.
- Always flag ambiguous clauses and total-weight discrepancies for human bid-manager review.
- Keep all RFP and pricing content strictly local; do not send sensitive tender text to external services.
