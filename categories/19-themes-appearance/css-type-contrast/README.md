# Typography Weight & Size Contrast QA (`css-type-contrast`)

字重字号与排版对比度阶梯审计器 — Pure Python 3.12 stdlib MCP plugin auditing typography roles and CSS font rules for WCAG AA/AAA contrast, minimum body sizes, thin-weight legibility hazards at small sizes, and comfortable line-height ratios.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_type_roles` | Audit typography role specs (size, weight, line-height, color) / 审计排版角色配置 |
| `check_wcag_text_rule` | Evaluate one text rule against WCAG normal/large AA & AAA thresholds / 校验单条文本规则 |
| `audit_css_typography` | Parse CSS rules checking small font sizes, thin weights, and fixed line-heights / 审计 CSS 排版规则 |
| `suggest_type_pairings` | Generate accessible body/heading/caption role defaults / 生成无障碍排版角色预设 |

## CLI Usage / 命令行用法

```bash
python -m src.css_type_contrast --list-tools
python -m src.css_type_contrast --tool check_wcag_text_rule --args '{"font_size_px": 14, "font_weight": 300, "fg_hex": "#475569", "bg_hex": "#ffffff"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
