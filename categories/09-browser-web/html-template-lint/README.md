# HTML Template Security Linter (`superai-html-template-lint`)

Offline HTML, Jinja2, and Handlebars-lite template security and markup-hygiene linter.
离线检测 HTML / Jinja / Handlebars 模板中的未转义原始输出、未闭合标签、重复属性与嵌套交互元素问题。

## Features / 核心功能

- Flag unescaped raw interpolation patterns: Jinja `|safe`, `{% autoescape false %}`, Handlebars triple-stash `{{{...}}}`, and `v-html` / `dangerouslySetInnerHTML`-style attributes.
- Detect unclosed or mismatched HTML tags (ignoring void elements) and duplicate attributes on the same element.
- Catch invalid nested interactive elements (e.g., `<button>` inside `<a>`, `<a>` inside `<a>`).
- Flag inline event handlers (`on*`) and unsafe URL schemes in `href`/`src` attributes.
- Produce a combined security & hygiene score with remediation suggestions.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `scan_raw_interpolations` | Detect unescaped raw template output cues (Jinja `|safe`, Handlebars `{{{...}}}`, `autoescape false`). |
| `check_template_markup` | Check unclosed tags, mismatched closing tags, duplicate attributes, and nested interactive elements. |
| `scan_inline_handlers` | Flag inline `on*` event handler attributes and unsafe `href`/`src` URI schemes. |
| `extract_template_vars` | Extract placeholder variable names and block constructs from Jinja/Handlebars-lite templates. |
| `template_lint_summary` | Combine interpolation, markup, and handler checks into a single score and remediation report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_template_lint --list-tools
python -m src.html_template_lint --tool scan_raw_interpolations --args '{"template": "<div>{{ user.name | safe }}</div>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tpl = '<section><h1>{{ title }}</h1><a href="/home">Home</a></section>'
res = handle_tool("template_lint_summary", {"template": tpl})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
