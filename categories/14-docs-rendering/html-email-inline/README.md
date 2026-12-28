# CSS-to-Inline-Style Email HTML Compiler (`html-email-inline`)

**邮件 CSS 样式内联化与兼容性编译器** — Pure Python 3.12 stdlib `html.parser` compiler converting simple `<style>` rules (`tag`, `.class`, `#id`, `tag.class`, and simple comma lists) into specificity-ordered inline `style="..."` attributes while stripping unsupported email CSS properties and reporting client-compatibility warnings.

## MCP Tools

- `inline_email_css`: parses `<style>` blocks, computes selector specificity, merges declarations with existing inline styles (preserving inline precedence), optionally removes unsupported properties, and strips `<style>`.
- `audit_email_compatibility`: scans HTML for unsupported CSS properties (`grid`, `flex`, `position`), `<script>` tags, external stylesheets, missing `alt` attributes, and payload size limits.
- `extract_style_rules`: returns parsed CSS rules, selectors, specificity tuples, and declarations.
- `strip_email_scripts`: removes disallowed `<script>` blocks and inline `on*` event handler attributes safely.

## CLI Usage

```bash
python -m src.html_email_inline --list-tools
python -m src.html_email_inline --tool inline_email_css --args '{"html_content": "<style>p { color: #333; }</style><p>Hello</p>"}'
```

## 中文说明

基于纯 Python 标准库 `html.parser` 的邮件 HTML 样式内联编译器，按选择器权重合并行内样式，剔除邮件客户端不支持的属性和危险脚本，并输出兼容性体检报告。
