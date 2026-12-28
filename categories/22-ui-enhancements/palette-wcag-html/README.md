# Interactive Zero-JS Color Swatch Spec Sheet (`superai-palette-wcag-html`)

## English

Pure Python 3.12 standard-library MCP plugin for converting brand/semantic hex palettes into `hex`, `rgb()`, `hsl()`, and `oklch()` representations, auditing WCAG 2.1 contrast ratios, and rendering print/screen zero-JS, zero-CDN HTML5 swatch spec sheets.

### Tools

- `convert_color_formats`: Convert a hex color into exact `hex`, `rgb()`, `hsl()`, and `oklch()` strings with relative luminance.
- `build_swatch_spec`: Generate structured swatch metadata with contrast ratios against light (`#ffffff`) and dark (`#0f172a`) ink and AA/AAA badges.
- `audit_spec_contrast`: Audit grouped palette tokens for text contrast compliance and return recommended accessible ink colors.
- `render_palette_spec_html`: Render a self-contained, zero-JS, zero-CDN, print-ready HTML5 color swatch spec sheet.

### CLI Usage

```bash
python -m src.palette_wcag_html --list-tools
python -m src.palette_wcag_html --tool convert_color_formats --args '{"hex_color":"#2563eb"}'
python -m src.palette_wcag_html --tool build_swatch_spec --args '{"groups":{"Brand":{"primary":"#2563eb","accent":"#0f766e"}}}'
python -m src.palette_wcag_html --tool audit_spec_contrast --args '{"groups":{"Brand":{"primary":"#2563eb","warn":"#facc15"}}}'
python -m src.palette_wcag_html --tool render_palette_spec_html --args '{"title":"Brand Palette","groups":{"Brand":{"primary":"#2563eb","danger":"#b91c1c"}}}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的零脚本交互式配色规范色卡生成器，零外部依赖、零 CDN 资源。

### 工具列表

- `convert_color_formats`：将十六进制色值精确转换为 `hex`、`rgb()`、`hsl()` 与 `oklch()` 格式并计算相对亮度。
- `build_swatch_spec`：生成包含浅色/深色文字对比度、推荐前景色及 AA/AAA 徽章的完整色卡元数据。
- `audit_spec_contrast`：审计分组配色令牌的对比度达标情况并推荐合规文字色。
- `render_palette_spec_html`：生成支持打印预览（`@media print`）的零 JS、零 CDN HTML5 色卡规范页面。

### 命令行用法

```bash
python -m src.palette_wcag_html --list-tools
python -m src.palette_wcag_html --tool render_palette_spec_html --args '{"title":"品牌色卡","groups":{"主色":{"brand":"#1d4ed8"}}}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
