# Prompt Template Variable & Schema Linter / 提示词模板变量与槽位契约质检器

`superai-prompt-var-linter` is a pure-stdlib MCP plugin for auditing `{{var}}` and `{var}` prompt templates, checking brace balance, generating JSON schemas, and safely rendering templates.

本插件为纯 Python 3.12 标准库实现的提示词模板变量质检器，支持未声明/未使用变量检查、花括号平衡检查、输入 JSON Schema 自动推导及安全占位符渲染。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_template` | Audits template placeholders against declared vars/defaults, checks unbalanced braces, mixed `{{}}`/`{}` styles, and duplicate slots. | 对照声明变量与默认值审计模板占位符，检查花括号失衡、混用双/单括号风格及命名规范。 |
| `infer_input_schema` | Infers a clean JSON Schema object (`properties`, `required`, descriptions, defaults) from a prompt template and optional defaults. | 从提示词模板与默认值推导规范的输入 JSON Schema 对象。 |
| `render_safe` | Safely substitutes declared `{{var}}`/`{var}` placeholders with caller values and defaults, raising or flagging unresolved slots. | 安全替换占位符并填充默认值，绝不触发任意表达式求值，清晰报告未解析槽位。 |
| `extract_template_inventory` | Inventories placeholder usage, frequency, and shared/conflicting variables across a library of prompt templates. | 盘点提示词模板库中的变量频次、跨模板复用情况与命名风格冲突。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_var_linter --list-tools
python -m src.prompt_var_linter --tool infer_input_schema --args '{"template":"Summarize {{doc}} in {{lang}}.","defaults":{"lang":"zh"}}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
