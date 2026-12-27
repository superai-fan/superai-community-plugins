# Brand Skin Builder · 品牌配色皮肤编译器

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin that compiles 1–3 brand seed hex colors into balanced light and dark UI semantic palettes, CSS custom properties, Tailwind-compatible JSON config, and pure-vector SVG preview cards.

### Features

- **1–3 Seed Derivation**: automatically derives missing secondary/accent colors via harmonious hue rotation when only 1 or 2 seeds are supplied.
- **Light & Dark Semantic Palettes**: emits `primary`, `primary-hover`, `secondary`, `accent`, `surface`, `surface-muted`, `border`, `text`, `text-muted`, `success`, `warn`, `error`, and `info` with WCAG-safe foreground colors.
- **Multi-Target Export**: CSS variables, Tailwind-compatible `theme.extend.colors` JSON with 50–950 primary scale, and XML-escaped self-contained SVG preview.

### MCP Tools

- `compile_brand_skin` — Derive light/dark semantic palettes, contrast checks, and CSS variables from 1–3 seed hex colors.
- `export_tailwind_config` — Export a Tailwind-compatible JSON config with 50–950 brand ramp and semantic tokens.
- `render_palette_svg` — Generate a self-contained SVG palette preview card with light and dark swatches.

### CLI Usage

```bash
python src/brand_skin_builder.py --list-tools
python src/brand_skin_builder.py --tool compile_brand_skin --args '{"seeds":["#2563EB"],"brand_name":"SuperAI"}'
```

## 中文说明

基于纯 Python 3.12 标准库的品牌配色皮肤编译器，从 1–3 个种子色自动推导明暗双色语义色板、CSS 变量、Tailwind JSON 配置及纯矢量 SVG 色卡预览。

### 核心能力

- **种子色推导**：仅输入 1–2 个品牌色时自动按色相和谐规则补全辅色与强调色。
- **语义令牌完备**：输出主色、悬停色、表面色、边框、文字、成功/警告/错误/信息等全套明暗令牌，并自动挑选高对比前景色。
- **多目标导出**：支持 CSS 自定义属性、包含 50–950 色阶的 Tailwind 配置 JSON 以及完全转义的离线 SVG 预览图。

### MCP 工具

- `compile_brand_skin` — 编译品牌明暗语义色板与 CSS 变量。
- `export_tailwind_config` — 导出 Tailwind 兼容的 JSON 主题配置。
- `render_palette_svg` — 渲染自包含 SVG 明暗色卡预览。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
