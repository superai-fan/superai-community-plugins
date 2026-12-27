# HTML Accessibility Auditor / HTML 无障碍静态审计器

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin using `html.parser` for static HTML accessibility auditing with zero external dependencies:

- **`audit_html`**: Checks `html[lang]`, `<title>`, heading hierarchy, missing `alt`, unlabeled form controls, ARIA role and reference sanity, duplicate `id` values, empty/generic link and button text, small inline tap targets, and inline hex color contrast ratios. Returns a 0–100 score, letter grade, severity breakdown, and line-numbered findings.
- **`check_contrast`**: Computes WCAG 2.1 contrast ratio for `#rgb` / `#rrggbb` foreground/background pairs with AA/AAA pass flags.
- **`summarize_landmarks`**: Extracts semantic landmarks and the heading outline tree.

### CLI Usage

```bash
python -m src.a11y_html_auditor --list-tools
python -m src.a11y_html_auditor --tool check_contrast --args '{"foreground":"#0f172a","background":"#ffffff"}'
```

## 中文

纯 Python 3.12 标准库（`html.parser`）实现的静态 HTML 无障碍审计 MCP 插件，零外部依赖：

- **`audit_html`**：检测 `html[lang]`、`<title>`、标题层级跳级、图片缺失 `alt`、表单控件缺失标签、ARIA 角色与引用有效性、重复 `id`、空链接或泛化链接文案、过小点击热区与内联颜色对比度，并输出 0–100 评分与等级。
- **`check_contrast`**：按 WCAG 2.1 算法计算十六进制前景色/背景色对比度及 AA/AAA 达标结果。
- **`summarize_landmarks`**：提取页面语义地标与标题大纲树。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
