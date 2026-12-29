# Bilingual Empty/404/Error Copy Linter (`ui-empty-copy-qa`)

双语空态与错误页文案行动引导质检器。

Pure Python 3.12 stdlib UX-writing linter validating bilingual (EN + ZH) empty-state, 404, offline, permission-denied, and error-page copy decks for concise headlines, helpful non-blaming body guidance, concrete next-step CTA buttons (avoiding vague "OK"/"Click here"), placeholder leak detection, and EN/ZH structural parity.

纯 Python 3.12 标准库双语文案质检工具，校验空态、404 与错误页的中英文标题、正文引导、明确行动按钮、禁止责备/技术堆栈腔调及双语占位符一致性。

## MCP Tools / 工具列表

1. **`audit_copy_deck`**: Evaluates a list of bilingual empty/404/error entries for missing fields, word-count bounds, blaming/jargon phrasing, vague CTAs, leaked placeholders, and `{var}` token parity between EN and ZH.
   全面质检双语文案条目中的字段缺失、长度越界、责备/术语语气、模糊按钮、未替换占位符及变量一致性。
2. **`check_cta_clarity`**: Checks individual EN/ZH CTA button labels against action-verb and vague-label heuristics.
   校验单个中英文 CTA 按钮文案是否具备清晰动词指引。
3. **`check_tone_safety`**: Scans copy strings for blaming words ("you failed", "illegal"), scary jargon ("fatal exception", "null pointer"), and robotic phrasing.
   扫描文案中的责备词、恐吓性报错术语与生硬措辞。
4. **`render_copy_card_html`**: Renders a zero-CDN bilingual HTML preview card comparing EN and ZH empty/error copy side by side with inline status badges.
   生成零外部 CDN 的双语空态/错误页并排预览 HTML 卡片。

## CLI Usage / 命令行用法

```bash
python -m src.ui_empty_copy_qa --list-tools
python -m src.ui_empty_copy_qa --tool audit_copy_deck --args '{"entries":[{"id":"search-empty","kind":"empty","title_en":"No matches found","title_zh":"未找到匹配项","body_en":"Try adjusting your filters or search terms.","body_zh":"请尝试调整筛选条件或搜索关键词。","cta_en":"Reset filters","cta_zh":"重置筛选"}]}'
python -m src.ui_empty_copy_qa --tool check_cta_clarity --args '{"cta_en":"OK","cta_zh":"确定"}'
python -m src.ui_empty_copy_qa --tool check_tone_safety --args '{"text":"Fatal exception: invalid user input"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
