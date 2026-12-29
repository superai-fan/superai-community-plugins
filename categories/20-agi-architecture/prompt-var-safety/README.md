# Template Slot Typing & Boundary Sanitizer (`superai-prompt-var-safety`)

**English** | Pure Python 3.12 stdlib MCP plugin that validates runtime prompt template bindings against typed slot schemas, enforces length caps and enum rules, detects delimiter breakouts (XML tags, code fences, triple quotes), and safely renders fenced prompt strings.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按类型化插槽 Schema 校验提示词运行时变量绑定，执行长度截断、枚举校验、XML/代码块/三引号定界符逃逸检测并安全渲染提示词。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `extract_template_slots` | Extract `{{slot}}` / `{slot}` placeholders and count duplicates / 提取模板中的插槽占位符与重复频次 |
| `validate_slot_bindings` | Validate variable values against type, length, enum, and regex / 按类型、长度、枚举与规则校验运行时变量 |
| `sanitize_slot_value` | Neutralize closing tags, code fences, and control chars / 清洗闭合标签、代码块围栏与异常控制字符 |
| `render_safe_prompt` | Validate, sanitize, wrap, and render a bound prompt safely / 校验、清洗、加界并安全渲染最终提示词 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_var_safety --list-tools
python -m src.prompt_var_safety --tool render_safe_prompt --args '{"template":"<doc>{{body}}</doc>","values":{"body":"hello"}}'
```
