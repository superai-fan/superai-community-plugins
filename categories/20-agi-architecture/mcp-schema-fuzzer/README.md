# MCP Tool Schema Contract & Edge-Case Tester / MCP 工具 Schema 契约与边界测试生成器

`superai-mcp-schema-fuzzer` is a pure-stdlib MCP plugin for auditing tool `inputSchema` contracts, generating deterministic boundary/invalid test cases, and estimating schema token overhead.

本插件为纯 Python 3.12 标准库实现的 MCP 工具契约审计与边界测试生成引擎，用于校验 `inputSchema` 规范性、生成确定性正/反例测试集以及评估工具定义 Token 膨胀。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_tool_specs` | Validates MCP tool names, descriptions, ambiguity phrases, required/property alignment, enum/type consistency, and schema depth. | 审计工具命名、描述清晰度、模糊用语、`required` 与 `properties` 对齐、类型与枚举一致性及嵌套深度。 |
| `generate_boundary_cases` | Generates deterministic valid minimal, valid maximal, missing-required, wrong-type, enum-violation, and min/max boundary test payloads. | 确定性生成最小合法、最大合法、缺失必填、类型错误、枚举越界及数值/长度边界测试用例。 |
| `validate_payload` | Validates a concrete JSON payload against a tool's `inputSchema` subset and returns field-level diagnostics. | 依据 `inputSchema` 子集校验具体参数载荷并返回字段级诊断信息。 |
| `analyze_token_bloat` | Estimates prompt token cost per tool spec, identifies verbose descriptions and duplicate keys, and suggests compaction savings. | 估算每个工具定义的上下文 Token 开销，识别冗长描述与重复结构并给出精简建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_schema_fuzzer --list-tools
python -m src.mcp_schema_fuzzer --tool generate_boundary_cases --args '{"tool":{"name":"search","description":"Search items","inputSchema":{"type":"object","properties":{"query":{"type":"string","minLength":1},"limit":{"type":"integer","minimum":1,"maximum":50}},"required":["query"]}}}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
