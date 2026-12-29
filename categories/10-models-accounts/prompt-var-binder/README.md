# Prompt Variable Binder / 提示词变量绑定校验器

Pure-Python 3.12 stdlib typed prompt-template registry and variable-binding validator with deterministic escaping and slot hygiene diagnostics.
纯 Python 3.12 标准库强类型提示词模板注册与变量绑定校验器，支持槽位类型/枚举/长度检查、安全转义及缺失/冗余变量检测。

- Homepage: <https://superai.fan/plugins/prompt-var-binder>
- License: MIT

## Features / 核心功能

- **Typed Slot Validation**: Enforces `str`, `int`, `float`, `bool`, `list`, `enum`, `min_len`, `max_len`, `required`, and `default` constraints per template variable.
  **强类型槽位校验**：按模板声明校验变量类型、枚举值、长度上限、必填性与默认值。
- **Deterministic Escaping**: Supports `none`, `xml`, `markdown_fence`, and `json_string` escaping modes to keep untrusted user values cleanly isolated from prompt instructions.
  **确定性转义**：支持 `xml`、`markdown_fence` 与 `json_string` 等转义模式，隔离不可信用户输入。
- **Unused & Missing Slot Detection**: Compares declared slot specs, template placeholders (`{{var}}` / `{var}`), and supplied runtime bindings.
  **缺失与冗余槽位检测**：对齐模板占位符、槽位定义与运行时参数。
- **Template Registry Helper**: Validates collections of named templates in batch and checks for duplicate names or undeclared slots.
  **模板注册表校验**：批量校验命名模板集合并检查冲突与未声明槽位。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `bind_template` | Validate and bind typed values into a prompt template with optional escaping. |
| `inspect_slots` | Extract template placeholders and compare them against declared slot specs. |
| `validate_registry` | Validate a named dictionary of templates and their slot schemas. |
| `escape_value` | Deterministically escape a binding string for XML, markdown fence, or JSON contexts. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_var_binder --list-tools
python -m src.prompt_var_binder --tool bind_template --args '{"template": "Task: {{task}} (limit={{n}})", "slots": {"task": {"type": "str", "required": true}, "n": {"type": "int", "default": 3}}, "values": {"task": "Summarize"}}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_var_binder import handle_tool

out = handle_tool(
    "bind_template",
    {
        "template": "<doc>{{body}}</doc>",
        "slots": {"body": {"type": "str", "escape": "xml", "max_len": 500}},
        "values": {"body": "a < b & c"},
    },
)
print(out["ok"], out["result"]["rendered"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
