# Decorative vs Informative Img/SVG A11y (`aria-img-svg-qa`)

装饰与信息性图片 SVG 无障碍属性审计器。

Pure Python 3.12 stdlib `html.parser` auditor verifying **WCAG 1.1.1 Non-text Content** across `<img>` and inline `<svg>` elements: missing `alt` attributes, filename-like/generic `alt` text (`image`, `IMG_1234.png`, `icon`), redundant "image of" prefixes, `aria-hidden="true"` conflicting with informative `alt`, inline SVGs lacking `role="img"` + `<title>`/`aria-label`, and `focusable="false"` advice for decorative SVG icons.

纯 Python 3.12 标准库 `html.parser` 非文本无障碍审计器，全面检查 `<img>` 与内联 `<svg>` 的 `alt` 缺失、文件名式无效文案、冗余前缀、装饰性 `aria-hidden` 冲突及 SVG `role="img"`/`<title>` 标注完整性。

## MCP Tools / 工具列表

1. **`audit_img_a11y`**: Inspects all `<img>` tags for missing `alt`, generic/placeholder/filename alt text, redundant prefixes ("image of", "picture of"), excessive length, and `alt` + `aria-hidden="true"` conflicts.
   检查所有 `<img>` 的 `alt` 属性完整性、占位/文件名/冗余前缀问题及 `aria-hidden` 冲突。
2. **`audit_svg_a11y`**: Audits inline `<svg>` elements verifying that decorative icons use `aria-hidden="true"` while informative charts/illustrations declare `role="img"` plus `<title>` or `aria-label`.
   审计内联 `<svg>` 装饰态与信息态标注规范（`aria-hidden` vs `role="img"` + `<title>`/`aria-label`）。
3. **`audit_media_a11y`**: Runs combined `<img>` and `<svg>` WCAG 1.1.1 audit with compliance score and remediation list.
   联合审计图片与 SVG，计算 WCAG 1.1.1 合规评分。
4. **`generate_accessible_svg_tag`**: Emits clean, WCAG-compliant decorative or informative inline `<svg>` wrapper markup.
   生成合规的装饰性或信息性 `<svg>` 包装代码。

## CLI Usage / 命令行用法

```bash
python -m src.aria_img_svg_qa --list-tools
python -m src.aria_img_svg_qa --tool audit_media_a11y --args '{"html":"<img src=\"cat.png\"><svg><path d=\"M0 0\"/></svg>"}'
python -m src.aria_img_svg_qa --tool audit_img_a11y --args '{"html":"<img src=\"a.png\" alt=\"image of a chart\">"}'
python -m src.aria_img_svg_qa --tool generate_accessible_svg_tag --args '{"decorative":false,"title":"Monthly revenue chart","inner":"<rect width=\"10\" height=\"10\"/>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
