# Tabs, Accordion & Disclosure ARIA Auditor (`aria-tabs-linter`)

选项卡手风琴与折叠面板 ARIA 审计器。

Pure Python 3.12 stdlib `html.parser` auditor checking WAI-ARIA authoring patterns for tabs (`role="tablist"`, `role="tab"`, `role="tabpanel"`), accordions (`aria-expanded`, heading-button hierarchy, region labeling), and disclosure controls (`aria-controls`, valid target linkage, duplicate IDs).

基于纯 Python 3.12 标准库 `html.parser` 的无障碍静态审计工具，全面检查选项卡、手风琴与折叠面板的 WAI-ARIA 角色、状态属性与面板 ID 关联完整性。

## MCP Tools / 工具列表

1. **`audit_tabs_aria`**: Validates `tablist`, `tab`, and `tabpanel` semantics, `aria-selected` validity and single-selection checks, `aria-controls` / `aria-labelledby` cross-links, and roving `tabindex` (`0` vs `-1`).
   校验选项卡角色层级、`aria-selected` 状态与唯一选中项、`aria-controls` 与 `aria-labelledby` 双向关联及 roving `tabindex`。
2. **`audit_disclosure_aria`**: Audits buttons and triggers using `aria-expanded` for accordion/disclosure compliance, checking boolean values, `aria-controls` targets, native button semantics, and heading wrappers.
   审计带有 `aria-expanded` 的折叠/手风琴触发器，检查布尔值、目标面板存在性、原生按钮语义及标题嵌套结构。
3. **`audit_widget_markup`**: Combined end-to-end audit running tabs, disclosure, and duplicate-ID checks over a single HTML snippet with severity summary and pass score.
   对单段 HTML 同时执行选项卡、折叠面板与重复 ID 综合审计并计算合规评分。
4. **`generate_accessible_tabs_html`**: Emits clean, accessible, zero-CDN HTML markup for a WAI-ARIA tabset with proper `id`, `aria-controls`, `aria-labelledby`, `aria-selected`, and `hidden` attributes.
   生成符合 WAI-ARIA 规范的零外部 CDN 选项卡 HTML 模板代码。

## CLI Usage / 命令行用法

```bash
python -m src.aria_tabs_linter --list-tools
python -m src.aria_tabs_linter --tool audit_tabs_aria --args '{"html":"<div role=\"tablist\"><button role=\"tab\" id=\"t1\" aria-selected=\"true\" aria-controls=\"p1\">One</button></div><div role=\"tabpanel\" id=\"p1\" aria-labelledby=\"t1\">Body</div>"}'
python -m src.aria_tabs_linter --tool audit_disclosure_aria --args '{"html":"<button aria-expanded=\"false\" aria-controls=\"d1\">Details</button><div id=\"d1\" hidden>Text</div>"}'
python -m src.aria_tabs_linter --tool audit_widget_markup --args '{"html":"<button aria-expanded=\"yes\">Bad</button>"}'
python -m src.aria_tabs_linter --tool generate_accessible_tabs_html --args '{"tabs":[{"id":"info","label":"Overview","content":"Ready"}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
