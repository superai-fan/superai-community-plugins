# Fallback Font Metric-Override Calculator (`css-font-metric`)

回退字体度量对齐与零布局偏移计算器 — Pure Python 3.12 stdlib MCP plugin calculating `size-adjust`, `ascent-override`, `descent-override`, and `line-gap-override` `@font-face` rules to eliminate Cumulative Layout Shift (CLS) during font swaps.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `calc_font_overrides` | Compute CSS override percentages from target and fallback metrics / 计算回退字体缩放与基线覆盖百分比 |
| `list_fallback_profiles` | List built-in local fallback font metric profiles / 查看内置本地回退字体度量预设 |
| `estimate_cls_risk` | Estimate pre- and post-override line-height and width shift risk / 评估覆盖前后行高与字宽偏移风险 |
| `generate_font_stack_css` | Emit complete `@font-face` fallback rules and CSS stack variables / 生成完整 `@font-face` 与字体栈变量 CSS |

## CLI Usage / 命令行用法

```bash
python -m src.css_font_metric --list-tools
python -m src.css_font_metric --tool list_fallback_profiles --args '{}'
python -m src.css_font_metric --tool calc_font_overrides --args '{"target_name": "Inter", "fallback_name": "Arial"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
