# Progressbar, Meter & Slider ARIA Auditor (`aria-progress-qa`)

进度条仪表与滑块无障碍 ARIA 审计器。

Pure Python 3.12 stdlib `html.parser` auditor checking **WAI-ARIA range widgets** (`role="progressbar"`, `role="meter"`, `role="slider"`, native `<progress>`, `<meter>`, `<input type="range">`) for accessible labels, numeric `aria-valuemin`/`aria-valuemax`/`aria-valuenow` validity, out-of-bounds values, `min >= max` errors, indeterminate states, keyboard focusability on sliders, and `aria-valuetext` clarity.

纯 Python 3.12 标准库 `html.parser` 审计工具，全面检查进度条、仪表与滑块等范围类控件的无障碍名称、数值边界合法性、滑块聚焦属性与语义文本。

## MCP Tools / 工具列表

1. **`extract_range_widgets`**: Extracts all explicit ARIA and native HTML5 range widgets (`progressbar`, `meter`, `slider`) with parsed bounds and accessible names.
   提取页面中所有显式 ARIA 及原生 HTML5 范围控件与其数值边界。
2. **`audit_range_widgets_aria`**: Checks accessible names, numeric parsing, `min < max`, `min <= now <= max`, slider `tabindex`, `aria-orientation`, and native attribute parity.
   审计范围控件的名称缺失、越界值、区间倒置、滑块聚焦缺失与冗余属性。
3. **`generate_accessible_range_html`**: Generates clean zero-CDN HTML markup for `progressbar`, `meter`, or `slider` widgets with valid ARIA attributes.
   生成零外部 CDN、符合 ARIA 规范的进度条/仪表/滑块 HTML 模板。
4. **`compute_percent_valuetext`**: Computes clean human-readable `aria-valuetext` labels (percentage, fraction, or unit-formatted) from numeric range bounds.
   根据当前值与上下界生成清晰的 `aria-valuetext` 朗读文本。

## CLI Usage / 命令行用法

```bash
python -m src.aria_progress_qa --list-tools
python -m src.aria_progress_qa --tool audit_range_widgets_aria --args '{"html":"<div role=\"progressbar\" aria-label=\"Upload\" aria-valuemin=\"0\" aria-valuemax=\"100\" aria-valuenow=\"60\"></div>"}'
python -m src.aria_progress_qa --tool generate_accessible_range_html --args '{"kind":"slider","label":"Volume","value":40,"min_val":0,"max_val":100}'
python -m src.aria_progress_qa --tool compute_percent_valuetext --args '{"value":3,"min_val":0,"max_val":4,"unit":"steps"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
