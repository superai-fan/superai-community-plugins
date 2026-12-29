# Button Hover/Active/Focus/Disabled Forge (`ui-color-states`)

按钮悬停聚焦禁用状态色阶生成工坊。

Pure Python 3.12 stdlib color generator deriving perceptually balanced `default`, `hover`, `active` (pressed), `focus-ring`, and `disabled` button states from any base hex color (light or dark surface), computing exact **WCAG 2.1 contrast ratios** for text (`>= 4.5:1`) and non-text UI indicators (`>= 3.0:1`), and exporting zero-CDN CSS variables and HTML swatch previews.

纯 Python 3.12 标准库实现的按钮状态配色工具，从基础 Hex 色值生成协调的默认、悬停、按下、聚焦环与禁用色阶，精确计算 WCAG 2.1 文本（>=4.5:1）与非文本（>=3:1）对比度，并输出零外部 CDN 的 CSS 变量与 HTML 预览。

## MCP Tools / 工具列表

1. **`generate_button_states`**: Derives `default`, `hover`, `active`, `focus_ring`, and `disabled` hex tokens with auto-selected accessible foreground text (`#ffffff` or `#111827`) and full WCAG contrast reports.
   生成按钮五大交互状态色值，自动匹配高对比度前景色并附带 WCAG 对比度审计结果。
2. **`check_state_contrast`**: Computes exact WCAG 2.1 relative luminance and contrast ratio between foreground/background hex pairs with AA/AAA and non-text pass flags.
   计算任意前景色/背景色 Hex 组合的相对亮度与 WCAG 2.1 对比度及 AA/AAA 合规标记。
3. **`export_states_css`**: Generates ready-to-use CSS custom properties (`--btn-*`) and selector rules for `:hover`, `:active`, `:focus-visible`, and `:disabled`.
   导出可直接使用的 CSS 自定义属性与交互伪类样式规则。
4. **`render_states_preview_html`**: Renders a self-contained zero-CDN HTML preview showcasing all button states with inline contrast badges.
   生成零外部 CDN 的按钮五态与对比度徽章 HTML 预览片段。

## CLI Usage / 命令行用法

```bash
python -m src.ui_color_states --list-tools
python -m src.ui_color_states --tool generate_button_states --args '{"base_hex":"#2563eb","surface_hex":"#ffffff"}'
python -m src.ui_color_states --tool check_state_contrast --args '{"fg_hex":"#ffffff","bg_hex":"#2563eb"}'
python -m src.ui_color_states --tool export_states_css --args '{"name":"primary","base_hex":"#2563eb"}'
python -m src.ui_color_states --tool render_states_preview_html --args '{"name":"primary","base_hex":"#2563eb"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
