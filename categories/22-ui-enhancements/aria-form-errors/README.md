# Accessible Form Error-Summary & Field QA (`superai-aria-form-errors`)

## English

Pure Python 3.12 standard-library MCP plugin that statically audits HTML form error wiring (`aria-invalid`, `aria-describedby`, error-summary anchor links, and required cues) and renders WCAG-compliant zero-CDN error-summary blocks.

### Tools

- `audit_form_error_wiring`: Verify `aria-invalid="true"` controls link via `aria-describedby` to valid, non-empty error elements and check required-field attributes.
- `audit_error_summary`: Audit top-level error summaries for focusability (`tabindex="-1"`), alert/group role, and valid `#field-id` anchor links.
- `render_error_summary_html`: Emit a semantic zero-CDN HTML error-summary box linked to each invalid field.
- `generate_form_error_report`: Run both wiring and summary audits together returning a 0–100 score and bilingual EN/ZH remediation notes.

### CLI Usage

```bash
python -m src.aria_form_errors --list-tools
python -m src.aria_form_errors --tool audit_form_error_wiring --args '{"html":"<input id=\"email\" aria-invalid=\"true\" aria-describedby=\"email-err\"><p id=\"email-err\" role=\"alert\">Invalid email</p>"}'
python -m src.aria_form_errors --tool audit_error_summary --args '{"html":"<div role=\"alert\" tabindex=\"-1\"><a href=\"#email\">Fix email</a></div><input id=\"email\">"}'
python -m src.aria_form_errors --tool render_error_summary_html --args '{"errors":[{"field_id":"email","label":"Email","message":"Enter a valid email address."}]}'
python -m src.aria_form_errors --tool generate_form_error_report --args '{"html":"<form><input id=\"u\" aria-invalid=\"true\"></form>"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的表单错误汇总区与字段无障碍关联审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_form_error_wiring`：校验 `aria-invalid="true"` 控件是否通过 `aria-describedby` 关联到存在的非空错误文本并检查必填属性。
- `audit_error_summary`：审计顶部错误汇总区的 `tabindex="-1"` 可聚焦性、角色语义及 `#field-id` 锚点有效性。
- `render_error_summary_html`：生成零 CDN、语义化的 HTML 错误汇总区组件。
- `generate_form_error_report`：综合输出 0–100 评分与中英双语修复建议。

### 命令行用法

```bash
python -m src.aria_form_errors --list-tools
python -m src.aria_form_errors --tool render_error_summary_html --args '{"errors":[{"field_id":"email","label":"邮箱","message":"请输入有效的邮箱地址。"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
