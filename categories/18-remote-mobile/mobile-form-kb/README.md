# mobile-form-kb

**Mobile Input Keyboard & Autofill Spec QA / 移动端软键盘类型与自动填充审计器**

Pure Python 3.12 stdlib plugin that audits HTML `<input>` markup and declarative JSON form specs for mobile keyboard ergonomics: `inputmode`, `enterkeyhint`, `autocomplete`, `autocapitalize`, `autocorrect`, and `spellcheck`. Flags missing `one-time-code` autofill, plain-text numeric/email inputs, auto-capitalized usernames, and emits patched mobile-ready HTML snippets.

纯 Python 3.12 标准库插件：审计 HTML `<input>` 与声明式 JSON 表单的移动端软键盘与自动填充规范（`inputmode`、`enterkeyhint`、`autocomplete`、`autocapitalize`、`autocorrect`），并输出一键优化的 HTML 输入标签。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_form_fields` | Audit declarative form field specs for keyboard type, autofill token, capitalization, and enterkeyhint. / 审计声明式表单字段的软键盘模式、自动填充令牌、大小写与回车提示。 |
| `audit_html_inputs` | Parse raw HTML `<input>` tags with stdlib `html.parser` and report mobile keyboard improvements. / 用标准库 `html.parser` 解析 HTML `<input>` 标签并给出移动端输入改进建议。 |
| `suggest_field_attributes` | Recommend canonical mobile keyboard attributes for a semantic field intent (e.g. `otp`, `email`, `amount`). / 为语义字段意图推荐标准移动端键盘与自动填充属性组合。 |
| `render_mobile_form_html` | Generate escaped, mobile-friendly `<form>` HTML with recommended keyboard and autofill attributes. / 生成严格转义且适配移动端软键盘与自动填充的 `<form>` HTML 代码。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_form_kb --list-tools

python -m src.mobile_form_kb --tool suggest_field_attributes --args '{"intent":"otp","is_last":true}'
```

## Testing / 测试

```bash
python -m pytest -q
```
