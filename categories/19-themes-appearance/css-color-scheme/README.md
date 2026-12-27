# CSS light-dark() & Dual-Theme Compiler (`css-color-scheme`)

CSS light-dark() 双模主题变量编译器 — Pure Python 3.12 stdlib MCP plugin compiling paired light/dark token maps into modern CSS `light-dark()` declarations alongside legacy `@media (prefers-color-scheme: dark)` and `[data-theme]` fallbacks.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `compile_light_dark_css` | Compile paired light/dark dicts into `light-dark()` + legacy fallbacks / 编译双模变量与兼容回退 CSS |
| `audit_dual_theme_parity` | Check missing keys and contrast ratios across light/dark maps / 校验浅深键对齐与对比度 |
| `convert_legacy_vars_to_light_dark` | Merge `:root` and dark-mode CSS vars into `light-dark()` / 将传统变量合并为 `light-dark()` |
| `build_theme_toggle_css` | Emit clean `color-scheme` rules for system/light/dark modes / 生成三态主题切换基础样式 |

## CLI Usage / 命令行用法

```bash
python -m src.css_color_scheme --list-tools
python -m src.css_color_scheme --tool compile_light_dark_css --args '{"light": {"bg": "#ffffff", "fg": "#0f172a"}, "dark": {"bg": "#0f172a", "fg": "#e2e8f0"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
