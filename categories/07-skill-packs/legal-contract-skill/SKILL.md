---
name: legal-contract-skill
description: Plain-language contract clause checklist analyzer (liability, IP, payment, termination, confidentiality), redline risk highlighter, and bilingual executive summary generator. Educational aid only — NOT legal advice.
---

# Contract Clause Checklist Skill / 合同条款自查技能包

> **IMPORTANT / 重要声明**: This skill is an educational checklist and triage aid only. It does **NOT** constitute legal advice and does **NOT** create an attorney-client relationship. Always consult qualified legal counsel before signing or negotiating binding agreements.
> 本技能包仅提供通用条款自查与通俗语言风险提示，**不构成正式法律意见**。签署或谈判前请务必咨询持证律师。

## Purpose / 适用场景

Use this skill to perform a structured first-pass reading of SaaS agreements, NDAs, vendor contracts, freelance SOWs, or service terms in English or Chinese before escalating specific questions to qualified counsel.

用于在提交律师审阅前，对常见商务合同、保密协议、服务协议或合作框架协议进行第一轮结构化条款清点与红线预筛。

## Workflow / 执行流程

1. **Clause Checklist (`analyze_clauses`) / 核心条款清点**: Verify presence of `liability`, `ip`, `payment`, `termination`, `confidentiality`, `dispute_resolution`, `warranty`, `force_majeure`, and `data_privacy`. Note missing protections explicitly.
2. **Highlight Redlines (`highlight_redlines`) / 红线风险提示**: Flag phrases commonly associated with heightened risk (e.g., unlimited liability, unilateral amendment/termination, silent auto-renewal, broad IP assignment, uncapped liquidated damages, perpetual exclusivity).
3. **Bilingual Summary (`build_bilingual_summary`) / 生成双语摘要**: Assemble an English + 中文 overview listing covered clauses, missing items, redline counts, overall review posture, and concrete questions to bring to legal counsel.

## Core Checklist / 核心审查维度

- **Liability (责任限制)**: Is liability capped? Are indirect/consequential damages addressed?
- **IP (知识产权)**: Who owns background IP vs. newly created deliverables?
- **Payment (付款条款)**: Are milestones, invoicing cycle, late fees, and taxes clear?
- **Termination (终止与退出)**: Are notice period, cure window, refund, and data export defined?
- **Confidentiality (保密义务)**: Are scope, exceptions, and survival period balanced?
- **Dispute Resolution / Data Privacy (争议解决与数据合规)**: Is governing law, venue, and privacy handling stated?

## Guardrails / 合规红线

- Always display the "NOT legal advice / 非正式法律意见" disclaimer in every output.
- Never instruct a user to sign a contract without professional review.
- Process contract text strictly offline; never transmit confidential agreements externally.
