# HTML Form Accessibility Checker / HTML 表单无障碍检查器

Pure-Python 3.12 stdlib HTML `<form>` accessibility and UX auditor powered by `html.parser`.
纯 Python 3.12 标准库 HTML `<form>` 无障碍与 UX 审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe Form Extraction**: Extracts forms, fieldsets, legends, labels, inputs, selects, textareas, buttons, and ARIA references using stdlib `html.parser`.
  **安全表单提取**：使用标准库 `html.parser` 提取表单、分组、标签、输入控件与 ARIA 关联属性。
- **WCAG Label & ARIA Audit**: Checks missing accessible labels, placeholder-only inputs, orphaned `label[for]`, duplicate IDs, broken `aria-describedby`, missing button `type`, and identity `autocomplete`.
  **无障碍与 ARIA 审计**：检查缺失标签、仅占位符提示、孤立 `label[for]`、重复 ID、无效 `aria-describedby`、按钮类型与自动填充标记。
- **UX Ergonomics Check**: Flags password forms using `GET`, numeric/tel fields lacking `inputmode`, and long forms lacking `<fieldset>`/`<legend>` grouping.
  **移动与交互体验检查**：检测密码表单误用 `GET`、缺失 `inputmode` 以及长表单缺少分组结构。
- **Accessible Field Generator**: Generates clean, WCAG-ready HTML form field markup with linked help text and hints.
  **无障碍字段生成**：生成符合无障碍规范的标签、输入控件与帮助文本 HTML 片段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_forms` | Parse HTML forms, controls, labels, and fieldsets safely. |
| `audit_form_a11y` | Audit form controls for label linkage, ARIA refs, IDs, autocomplete, and button types. |
| `audit_form_ux` | Audit mobile/UX ergonomics including `inputmode`, `GET` password risk, and grouping. |
| `check_label_linkage` | Map each control to its effective accessible label source and list orphan labels. |
| `generate_accessible_field` | Generate a clean, accessible HTML form field snippet. |

## CLI Usage / 命令行用法

```bash
python -m src.form_a11y_checker --list-tools
python -m src.form_a11y_checker --tool generate_accessible_field --args '{"field_id": "email", "label": "Email address", "input_type": "email", "autocomplete": "email", "required": true}'
```

## Python API Example / Python 调用示例

```python
from src.form_a11y_checker import handle_tool

out = handle_tool("audit_form_a11y", {"html": '<form><label for="u">User</label><input id="u" name="user" autocomplete="username" /><button type="submit">Go</button></form>'})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
