# Accessible Focus-Visible Ring Token Forge (`css-focus-ring`)

无障碍键盘焦点环样式与对比度工坊 — Pure Python 3.12 stdlib MCP plugin generating dual-layer `:focus-visible` ring CSS verified >= 3:1 against both light and dark surfaces, with automatic brand-color contrast tuning and `forced-colors` fallbacks.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `generate_focus_ring_css` | Emit dual-layer `:focus-visible` CSS with contrast verification / 生成双层键盘焦点环样式 CSS |
| `audit_focus_contrast` | Verify outer/inner ring contrast >= 3:1 on light and dark surfaces / 审计焦点环在浅深背景的对比度 |
| `derive_focus_pair` | Tune a brand hex into accessible light/dark focus ring pairs / 从品牌色推导无障碍浅深焦点色对 |
| `export_focus_tokens` | Export CSS custom properties and JSON tokens for focus variants / 导出焦点环变量与 JSON 令牌 |

## CLI Usage / 命令行用法

```bash
python -m src.css_focus_ring --list-tools
python -m src.css_focus_ring --tool derive_focus_pair --args '{"brand_hex": "#4f46e5"}'
python -m src.css_focus_ring --tool generate_focus_ring_css --args '{"brand_hex": "#2563eb", "width_px": 2}'
```

## Testing / 测试

```bash
python -m pytest -q
```
