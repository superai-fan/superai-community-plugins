# Tool Parameter Inferrer / 工具参数槽位推断器

Offline deterministic natural-language-to-MCP-argument slot filler built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线自然语言工具参数槽位推断插件，零网络依赖。

## Features / 核心功能

- Extract typed entity slots from bilingual EN/ZH utterances: ISO dates, emails, URLs, numbers, percentages, booleans, and quoted strings.
- Map extracted entities and explicit `key=value` hints onto target MCP `inputSchema` properties with confidence scores.
- Validate inferred argument dictionaries against required fields, primitive types, enums, and numeric bounds.
- Generate concise bilingual clarification prompts for missing required parameters or low-confidence matches.

- 从中英文自然语言语句中抽取 ISO 日期、邮箱、URL、数值、百分比、布尔与引号字符串等实体槽位。
- 结合显式键值提示与类型/枚举规则将槽位映射到目标 MCP 工具的 `inputSchema` 并输出置信度。
- 依据必填字段、基础类型、枚举集合与数值范围校验推断结果。
- 针对缺失必填参数或低置信度推断生成简洁的双语追问提示。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_slots` | Extract raw typed entities (dates, emails, urls, numbers, booleans, quotes) from text. | 从自然语言中抽取日期、邮箱、URL、数值、布尔与引号等原始槽位。 |
| `infer_tool_args` | Fill a target MCP `inputSchema` from an utterance with per-field confidence scores. | 将自然语言语句填充为符合 `inputSchema` 的参数字典与置信度。 |
| `validate_inferred_args` | Validate inferred arguments against schema required keys, types, enums, and bounds. | 按 Schema 校验推断参数的必填键、类型、枚举与范围。 |
| `suggest_clarification` | Emit targeted follow-up questions for missing or low-confidence parameters. | 针对缺失或低置信度参数生成引导追问建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_param_infer --list-tools
python -m src.tool_param_infer --tool extract_slots --args '{"text": "Run report for 2026-12-01 limit=10 notify ops@example.com"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

schema = {
    "type": "object",
    "required": ["date", "format"],
    "properties": {
        "date": {"type": "string", "format": "date"},
        "format": {"type": "string", "enum": ["json", "csv"]},
        "limit": {"type": "integer"},
    },
}
res = handle_tool("infer_tool_args", {"text": "Export csv on 2026-12-26 limit=20", "input_schema": schema})
assert res["ok"] is True
print(res["result"]["args"], res["result"]["ready_to_call"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
