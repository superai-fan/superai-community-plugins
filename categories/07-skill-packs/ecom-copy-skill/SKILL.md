---
name: ecom-copy-skill
description: Structured e-commerce selling-point copywriter supporting AIDA, PAS, and FAB frameworks, product title SEO scoring, and advertising compliance forbidden-word linting (EN/ZH).
---

# E-Commerce Copywriting Skill / 电商卖点文案技能包

## Purpose / 适用场景

Use this skill when drafting, auditing, or optimizing e-commerce product detail copy, marketplace search titles, live-stream hooks, or ad creatives in English or Chinese.

用于电商详情页卖点撰写、平台搜索标题优化、直播间开场钩子以及投放广告文案的生成与合规预检（支持中英文）。

## Workflow / 执行流程

1. **Collect Product Facts / 收集商品事实**: Gather `product_name`, `audience`, verified `features`, real user `pain_points`, measurable `benefits`, target `keywords`, and `cta`. Never invent certifications, test results, or clinical effects.
2. **Choose Copy Framework / 选择文案框架**:
   - `AIDA` (Attention -> Interest -> Desire -> Action): Best for hero banners, ads, and launch posts.
   - `PAS` (Problem -> Agitation -> Solution): Best for pain-point-driven problem-solving products.
   - `FAB` (Feature -> Advantage -> Benefit): Best for spec sheets and comparison cards.
3. **Draft & Call `generate_copy` / 生成结构化文案**: Run `generate_copy` to assemble consistent sections and clean Markdown output.
4. **Score Search Title (`score_title_seo`) / 标题 SEO 评分**: Validate length balance, primary keyword coverage, numeric specs, and anti-stuffing hygiene. Aim for score `>= 75`.
5. **Lint Compliance (`lint_forbidden_words`) / 违禁词合规预检**: Scan both title and body copy for absolute superlatives, unsubstantiated medical claims, fake scarcity, and guaranteed-result wording. Fix all `high` severity hits before publishing.

## Title SEO Rubric / 标题 SEO 评分标准 (0–100)

| Dimension | Weight | Criteria |
| --- | ---: | --- |
| Length suitability | 25 | Optimal 24–60 chars (ZH) or 45–120 chars (EN) without truncation |
| Keyword coverage | 30 | Target keywords present cleanly near the front |
| Spec / numeric clarity | 15 | Includes size, count, capacity, wattage, or material spec |
| Value / scenario signal | 15 | Communicates clear use case or benefit trigger |
| Anti-stuffing & readability | 15 | Avoids duplicate words and excessive symbol noise |

## Input / Output Contract / 输入输出格式

- **Inputs**: Structured JSON arguments via MCP/DSH tool calls (`generate_copy`, `score_title_seo`, `lint_forbidden_words`).
- **Outputs**: Deterministic envelope `{"ok": true, "result": {...}}` or `{"ok": false, "error": "..."}`.

## Guardrails / 合规红线

- Do not fabricate awards, patents, authority endorsements, or medical efficacy claims.
- Treat forbidden-word lint results as a pre-publish screening aid, not a formal legal opinion.
- Flag missing substantiation data explicitly instead of filling gaps with exaggerated claims.
- Keep all drafts strictly offline; never fetch external competitor pages or embed user PII.
