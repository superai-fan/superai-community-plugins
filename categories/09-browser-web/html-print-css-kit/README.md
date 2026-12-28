# Print & PDF Stylesheet Auditor / 打印与 PDF 样式审计器

Pure-Python 3.12 stdlib `@page` and `@media print` CSS stylesheet auditor and template generator.
纯 Python 3.12 标准库 `@page` 与 `@media print` CSS 打印样式审计及脚手架生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **`@page` & `@media print` Parsing**: Extracts page boxes, sizes (A4/Letter/A3/Legal/custom), orientation, margins, and print-scoped rules safely.
  **打印规则解析**：提取 `@page` 纸张尺寸、方向、边距及 `@media print` 作用域内的全部规则。
- **Pagination & Readability Audit**: Verifies `break-inside: avoid` on figures/tables/cards, `orphans`/`widows` thresholds, link URL expansion (`a::after { content: " (" attr(href) ")"; }`), `print-color-adjust`, and dark-background ink warnings.
  **分页与可读性审计**：检测 `break-inside: avoid`、孤行/寡行控制、链接地址展开、颜色保留策略及深色背景浪费墨水风险。
- **Page Geometry Calculator**: Computes printable content area in millimeters and inches for A4, Letter, Legal, and A3 layouts with margins.
  **版心尺寸计算**：计算 A4/Letter/Legal/A3 在给定边距下的可用版心宽高。
- **Print Stylesheet Generator**: Generates clean, production-ready `@page` + `@media print` CSS templates.
  **打印模板生成**：一键生成完整、易读、兼容主流浏览器 PDF 导出的打印样式表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_print_rules` | Extract `@page` and `@media print` blocks and declarations from CSS. |
| `audit_print_css` | Audit print/PDF stylesheet quality, margins, breaks, orphans/widows, and ink risks. |
| `calc_printable_area` | Compute printable width and height in mm/inches for a paper size and margins. |
| `generate_print_stylesheet` | Generate a complete `@page` + `@media print` CSS template. |
| `check_print_readiness` | Score a stylesheet for PDF export readiness (0-100 and grade). |

## CLI Usage / 命令行用法

```bash
python -m src.html_print_css_kit --list-tools
python -m src.html_print_css_kit --tool calc_printable_area --args '{"page_size": "A4", "margin_mm": 15}'
```

## Python API Example / Python 调用示例

```python
from src.html_print_css_kit import handle_tool

out = handle_tool("generate_print_stylesheet", {"page_size": "A4", "orientation": "portrait"})
print(out["ok"], out["result"]["audit"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
