---
name: creator-topic-skill
description: Self-media creator workflow for generating content topic matrices, scoring hooks and headlines, building weekly calendars, and adapting posts across social platforms (EN/ZH).
---

# Creator Topic & Calendar Skill / 自媒体选题与排期技能包

## Purpose / 适用场景

Use this skill to plan editorial themes, brainstorm angles across pillars, tighten opening hooks and titles, schedule a balanced weekly publishing cadence, and repurpose one core idea for multiple platforms.

用于自媒体账号规划内容支柱、批量产出多角度选题、打磨开头钩子与标题、制定周度发布排期表，以及将一篇核心稿件适配到小红书、知乎、公众号、B站、X 或 YouTube 等平台。

## Workflow / 执行流程

1. **Generate Topic Matrix (`generate_topic_matrix`) / 生成选题矩阵**: Combine `pillars` with diverse angles (`tutorial`, `contrarian`, `case_study`, `listicle`, `story`, `teardown`).
2. **Score Headlines (`score_headline`) / 标题与钩子评分**: Validate specificity, curiosity gap, audience clarity, length, and avoid clickbait penalties. Aim for `>= 75`.
3. **Build Weekly Calendar (`build_content_calendar`) / 制定周度排期**: Balance pillars, formats, and platforms across publishing days with clear hooks and CTAs.
4. **Adapt Platform Format (`adapt_platform_format`) / 跨平台格式适配**: Trim or restructure the draft to match character caps, hashtag count, hook placement, and native CTA norms.

## Headline Scoring Rubric / 标题评分维度 (0–100)

| Dimension | Weight | Criteria |
| --- | ---: | --- |
| Length fit | 20 | Clear and scannable (14–34 ZH / 35–85 EN) |
| Specificity & numbers | 25 | Concrete count, timeframe, or outcome |
| Curiosity / contrast | 25 | Tension, question, or clear promise |
| Audience / value clarity | 20 | Signals who benefits or what is solved |
| Anti-clickbait hygiene | 10 | Avoids spammy punctuation and hype clichés |

## Input / Output Contract / 输入输出格式

- **Inputs**: JSON arguments to `generate_topic_matrix`, `score_headline`, `build_content_calendar`, or `adapt_platform_format`.
- **Outputs**: Uniform envelope `{"ok": true, "result": {...}}` or `{"ok": false, "error": "..."}`.

## Guardrails / 合规红线

- Do not generate deceptive clickbait, fake news, or plagiarized drafts.
- Respect each platform's disclosure norms for sponsored or affiliate content.
- Keep creator drafts local; never auto-publish or call external platform APIs.
