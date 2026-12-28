# JSON Schema to Accessible Form Builder (`superai-form-schema-ui`)

## English

Pure Python 3.12 standard-library MCP plugin for turning JSON Schema definitions into semantic WCAG 2.1 AA HTML5 forms with strict bilingual EN/ZH validation and accessibility auditing. Zero external dependencies, zero CDN assets.

### Tools

- `render_accessible_form`: Render a JSON Schema into self-contained HTML5 form markup with proper `<label for>`, `<fieldset><legend>`, `aria-required`, `aria-describedby`, `role="alert"` error slots, and optional bilingual EN/ZH chrome.
- `validate_form_payload`: Validate submitted JSON payloads against `type`, `required`, `enum`, `const`, `minLength`, `maxLength`, `pattern`, `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `minItems`, `maxItems`, `uniqueItems`, `format` (`email`, `uri`, `date`, `uuid`, `ipv4`), and `additionalProperties`. Returns field-level EN + ZH error messages.
- `audit_form_accessibility`: Audit rendered HTML form markup for missing labels, duplicate IDs, positive `tabindex` traps, ungrouped radio inputs, and missing `aria-describedby` or autocomplete hints.
- `extract_default_payload`: Generate an initial payload dictionary populated from schema `default` values.

### CLI Usage

```bash
python -m src.form_schema_ui --list-tools
python -m src.form_schema_ui --tool render_accessible_form --args '{"schema":{"title":"Signup","type":"object","required":["email"],"properties":{"email":{"type":"string","format":"email","title":"Email"}}}}'
python -m src.form_schema_ui --tool validate_form_payload --args '{"schema":{"type":"object","required":["email"],"properties":{"email":{"type":"string","format":"email"}}},"payload":{"email":"bad"}}'
python -m src.form_schema_ui --tool audit_form_accessibility --args '{"html":"<form><input type=\"text\" id=\"a\"></form>"}'
python -m src.form_schema_ui --tool extract_default_payload --args '{"schema":{"type":"object","properties":{"role":{"type":"string","default":"viewer"}}}}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的 JSON Schema 无障碍表单生成器，零外部依赖、零 CDN 资源。

### 工具列表

- `render_accessible_form`：将 JSON Schema 渲染为自包含的 WCAG 语义化 HTML5 表单，包含 `<label for>`、`<fieldset><legend>`、`aria-required`、`aria-describedby` 与 `role="alert"` 错误占位区域，支持 `en` / `zh` 界面文案。
- `validate_form_payload`：严格校验表单提交数据，支持常见约束与 `email`、`uri`、`date`、`uuid`、`ipv4` 格式，返回字段级中英双语错误明细。
- `audit_form_accessibility`：审计 HTML 表单的可访问性缺陷（缺失标签、重复 ID、正数 `tabindex`、缺少 `aria-describedby` 与自动填充提示等），输出评分与改进建议。
- `extract_default_payload`：从 Schema 中提取默认表单数据对象。

### 命令行用法

```bash
python -m src.form_schema_ui --list-tools
python -m src.form_schema_ui --tool render_accessible_form --args '{"schema":{"title":"注册","type":"object","required":["email"],"properties":{"email":{"type":"string","format":"email","title":"邮箱"}}},"locale":"zh"}'
python -m src.form_schema_ui --tool validate_form_payload --args '{"schema":{"type":"object","required":["email"],"properties":{"email":{"type":"string","format":"email"}}},"payload":{"email":"bad"}}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
