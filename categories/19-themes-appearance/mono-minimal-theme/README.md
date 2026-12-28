# Mono Minimal Theme · 极简黑白主题包

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin that generates high-contrast monochrome minimal design-token theme packs with zero external dependencies.

### Features

- **Presets**: `pure` (razor `#000000` / `#FFFFFF`), `soft` (ink charcoal & paper), and `swiss` (editorial neutral).
- **Density & Radius**: configurable spacing density (`compact`, `default`, `airy`) and corner radius (`sharp`, `subtle`, `pill`).
- **Exports**: semantic light/dark JSON tokens, CSS custom properties (`:root`, `[data-theme="dark"]`, `@media (prefers-color-scheme: dark)`), WCAG 2.1 contrast report, and self-contained HTML preview.

### MCP Tools

- `generate_mono_theme` — Generate monochrome light/dark JSON tokens and CSS custom properties.
- `audit_mono_contrast` — Compute WCAG 2.1 luminance contrast ratios and AA/AAA grades for key pairs.
- `render_mono_preview` — Render a self-contained HTML preview card (inline CSS only, no external assets).

### CLI Usage

```bash
python src/mono_minimal_theme.py --list-tools
python src/mono_minimal_theme.py --tool generate_mono_theme --args '{"preset":"soft","density":"default"}'
```

## 中文说明

基于纯 Python 3.12 标准库的高对比度极简黑白主题包插件，零外部依赖，支持离线生成设计令牌与预览。

### 核心能力

- **内置风格**：`pure`（纯粹黑白）、`soft`（纸墨柔黑）、`swiss`（瑞士网格中性灰）。
- **密度与圆角**：支持 `compact` / `default` / `airy` 密度与 `sharp` / `subtle` / `pill` 圆角预设。
- **输出格式**：JSON 语义令牌、CSS 自定义属性、WCAG 2.1 对比度报告以及完全内联的明暗双色 HTML 预览。

### MCP 工具

- `generate_mono_theme` — 生成极简黑白明暗双色 JSON 令牌与 CSS 变量。
- `audit_mono_contrast` — 计算关键前景色/背景色组合的 WCAG 2.1 对比度与 AA/AAA 等级。
- `render_mono_preview` — 输出无外部依赖、全转义的明暗双色 HTML 预览文档。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
