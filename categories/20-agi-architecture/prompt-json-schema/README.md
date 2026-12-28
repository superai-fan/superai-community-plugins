# Prompt-to-JSON-Schema Output Contract QA (`superai-prompt-json-schema`)

**English** | Pure Python 3.12 stdlib MCP plugin that audits structured-output prompts against their attached JSON Schema, checking 1:1 field-name parity, required-key coverage, enum alignment, and undocumented schema constraints.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于审计结构化输出提示词与附带 JSON Schema 之间的契约一致性，检查字段名、必填键、枚举值以及未在提示词中声明的约束条件。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_contract_alignment` | Compare prompt field/enum mentions against JSON Schema 1:1 / 对比提示词字段与枚举提及是否与 Schema 对齐 |
| `extract_schema_contract` | Summarize schema properties, required keys, enums, and bounds / 提取 Schema 属性、必填项、枚举与数值边界 |
| `generate_contract_clause` | Render canonical prompt output instructions from a JSON Schema / 由 JSON Schema 生成规范的提示词输出条款 |
| `check_enum_parity` | Check enum literal coverage and drift between prompt and schema / 检查提示词与 Schema 间枚举字面量对齐情况 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_json_schema --list-tools
python -m src.prompt_json_schema --tool extract_schema_contract --args '{"schema":{"type":"object","required":["status"],"properties":{"status":{"type":"string","enum":["ok","fail"]}}}}'
```
