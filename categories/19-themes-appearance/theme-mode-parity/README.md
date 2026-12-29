# Light/Dark/High-Contrast Token Parity QA (`theme-mode-parity`)

明暗高对比三模令牌对齐与覆盖审计器 — Pure Python 3.12 stdlib MCP plugin auditing `light`, `dark`, and `high_contrast` token maps for exact key symmetry, AAA contrast uplift, and compiling unified tri-mode CSS stylesheets.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_mode_parity` | Check key parity and AAA contrast across light/dark/high-contrast maps / 审计三模键名对齐与对比度 |
| `diff_theme_modes` | Compare any two theme maps listing added/removed/changed tokens / 对比两套主题令牌差异 |
| `synthesize_high_contrast` | Generate a high-contrast AAA variant from a base map / 由基础主题自动合成高对比方案 |
| `export_tri_mode_css` | Compile unified CSS covering `:root`, dark mode, and `prefers-contrast: more` / 导出三模 CSS |

## CLI Usage / 命令行用法

```bash
python -m src.theme_mode_parity --list-tools
python -m src.theme_mode_parity --tool synthesize_high_contrast --args '{"base_tokens": {"bg": "#ffffff", "text": "#475569", "border": "#cbd5e1"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
