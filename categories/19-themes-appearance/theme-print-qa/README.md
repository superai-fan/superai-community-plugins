# Print-Mode Ink-Saving & Page-Break Auditor (`theme-print-qa`)

打印样式省墨与分页断行静态审计器 — Pure Python 3.12 stdlib MCP plugin auditing CSS `@media print` stylesheets for ink-wasting dark backgrounds, missing `break-inside: avoid` / `break-after: avoid` guards, tiny print fonts, missing `@page` rules, and missing link URL reveals.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_print_css` | Audit `@media print` stylesheets for ink waste, breaks, fonts, and URL reveals / 审计打印 CSS 的省墨性、分页、字号与链接展示 |
| `extract_print_rules` | Extract all `@media print` and `@page` rules / 提取 `@media print` 与 `@page` 规则明细 |
| `check_ink_efficiency` | Estimate ink density score for print background declarations / 评估打印背景声明的耗墨指数 |
| `generate_print_patch` | Generate a drop-in ink-saving `@media print` patch stylesheet / 生成可直接使用的省墨打印样式补丁 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_print_qa --list-tools
python -m src.theme_print_qa --tool audit_print_css --args '{"css": "@media print { body { background: #111; } }"}'
python -m src.theme_print_qa --tool generate_print_patch --args '{"page_size": "A4"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
