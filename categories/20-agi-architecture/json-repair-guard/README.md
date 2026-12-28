# Malformed LLM JSON Repair & Validator / 大模型残缺 JSON 修复与契约校验器

`superai-json-repair-guard` is a pure-stdlib MCP plugin for deterministically repairing malformed LLM JSON outputs, coercing values against a JSON Schema subset, and emitting structured repair audit logs.

本插件为纯 Python 3.12 标准库实现的残缺 JSON 修复与契约校验器，可安全处理 Markdown 围栏、多余说明文本、尾随逗号、注释、单引号、未加引号键名及截断闭合问题。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `repair_json` | Repairs malformed LLM JSON text and returns parsed value, normalized JSON string, and ordered list of applied repair actions. | 修复残缺 JSON 文本并返回解析对象、标准化 JSON 字符串与按序记录的修复日志。 |
| `repair_and_validate` | Repairs raw JSON text, optionally coerces scalar types (`"42"` -> `42`, `"true"` -> `true`), and validates against a JSON Schema subset. | 先修复残缺 JSON，可选按 Schema 进行安全标量强转，再执行契约校验与字段级报错。 |
| `extract_json_blocks` | Scans mixed prose/Markdown text to extract and repair all embedded JSON objects or arrays. | 从混杂说明文本与 Markdown 中扫描提取并修复所有内嵌 JSON 对象或数组。 |
| `diagnose_json_errors` | Explains structural defects (unbalanced brackets, trailing commas, smart quotes, comments, truncation) without mutating input. | 诊断输入文本中的 JSON 语法缺陷（括号失衡、尾随逗号、智能引号、注释与截断等）。 |

## CLI Usage / 命令行用法

```bash
python -m src.json_repair_guard --list-tools
python -m src.json_repair_guard --tool repair_json --args '{"raw":"```json\n{ok: True, count: 3,}\n```"}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
