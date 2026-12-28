# Print & PDF Stylesheet Compiler (`superai-print-css-studio`)

Pure Python 3.12 stdlib generator and auditor for `@media print` and CSS Paged Media (`@page`) stylesheets.

纯 Python 3.12 标准库实现的打印与 PDF 导出样式编译器与体检工具。

## Features / 核心功能

- **Paper Presets / 纸张预设**: `A4`, `A4_LANDSCAPE`, `A5`, `LETTER`, `LETTER_LANDSCAPE`, `SLIDE_16_9`, `SLIDE_4_3`.
- **Margin Boxes / 运行页眉页脚**: Safe `@top-*` and `@bottom-*` rules with `counter(page)` and `counter(pages)`.
- **Pagination Hygiene / 分页与断页**: Orphan/widow thresholds, heading `break-after: avoid`, card/code/figure `break-inside: avoid`, repeating `thead`.
- **Ink-Saver Reset / 省墨重置**: Flattens dark backgrounds, removes drop shadows, and optionally appends printable link URLs.
- **Stylesheet Audit / 打印样式审计**: Detects clipping (`overflow: hidden`), fixed/sticky overlays, missing `@page`, and unguarded tables.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_print_css` | Compile a customized `@page` and `@media print` stylesheet with paper, margins, headers/footers, and ink-saver reset. |
| `audit_print_css` | Inspect existing CSS text for print/PDF layout hazards and pagination gaps. |
| `compute_printable_area` | Calculate printable content box dimensions in millimeters and CSS pixels (96 DPI). |
| `list_print_presets` | Return available paper sizes, margin profiles, and recommended typography defaults. |

## CLI Usage / 命令行用法

```bash
python -m src.print_css_studio --list-tools

python -m src.print_css_studio --tool generate_print_css --args '{"paper": "A4", "header_left": "Technical Spec", "show_page_numbers": true}'

python -m src.print_css_studio --tool compute_printable_area --args '{"paper": "LETTER", "margin": "wide"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
