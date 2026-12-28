# Static HTML Cumulative Layout Shift QA (`layout-cls-audit`)

静态 HTML 布局偏移 CLS 风险审计器。

Pure Python 3.12 stdlib `html.parser` scanner inspecting static HTML for **Cumulative Layout Shift (CLS)** root causes before pages reach production: unsized `<img>`/`<video>`/`<iframe>`/`<embed>`/`<canvas>` elements, missing `aspect-ratio` reservations, empty dynamic ad/widget/banner slots without `min-height`, non-lazy below-the-fold media hints, and font-loading traps.

纯 Python 3.12 标准库 `html.parser` 静态审计器，在上线前识别造成 CLS（累积布局偏移）的典型问题：缺少宽高的媒体标签、未预留 `min-height` 的动态插槽/公告横幅及缺失的字体预加载提示。

## MCP Tools / 工具列表

1. **`audit_media_dimensions`**: Flags `<img>`, `<video>`, `<iframe>`, `<canvas>`, and `<embed>` elements lacking explicit `width`+`height` attributes or inline `aspect-ratio` CSS reservations.
   检查 `<img>`/`<video>`/`<iframe>`/`<canvas>`/`<embed>` 是否具备显式 `width`/`height` 或 `aspect-ratio` 尺寸预留。
2. **`audit_dynamic_slots`**: Detects empty or placeholder containers (`data-slot`, `data-ad`, `role="banner"`, `.toast`/`.banner` hints) missing `min-height` or `height` reservation and late-injected top-banner risks.
   检测缺少 `min-height` 预留的动态广告/组件插槽及顶部晚注入横幅风险。
3. **`audit_html_cls`**: Runs combined media-dimension, dynamic-slot, and `<head>` font/style CLS checks with weighted risk score (`good`, `needs-improvement`, `poor`).
   执行完整的 CLS 综合静态审计并给出风险等级与评分。
4. **`generate_cls_fix_suggestions`**: Emits copy-paste HTML/CSS remediation snippets (`width`/`height`, `aspect-ratio`, `min-height`, `contain-intrinsic-size`) derived from audit findings.
   根据审计结果生成可直接粘贴的 HTML/CSS 修复代码片段。

## CLI Usage / 命令行用法

```bash
python -m src.layout_cls_audit --list-tools
python -m src.layout_cls_audit --tool audit_media_dimensions --args '{"html":"<img src=\"hero.png\" alt=\"Hero\">"}'
python -m src.layout_cls_audit --tool audit_dynamic_slots --args '{"html":"<div id=\"ad-top\" data-slot=\"banner\"></div>"}'
python -m src.layout_cls_audit --tool audit_html_cls --args '{"html":"<html><head></head><body><img src=\"a.png\" width=\"400\" height=\"300\"></body></html>"}'
python -m src.layout_cls_audit --tool generate_cls_fix_suggestions --args '{"html":"<iframe src=\"embed.html\"></iframe>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
