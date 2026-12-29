# MCP Tool Boundary QA Generator / 工具参数边界测试生成器

Pure-Python 3.12 stdlib generator for defensive JSON-Schema boundary and negative QA payloads from MCP `TOOL_SPEC` entries, plus handler error-compliance scoring.
纯 Python 3.12 标准库离线 MCP 工具参数边界与负向测试用例生成器，依据 `TOOL_SPEC` 自动合成合法/缺必填/错类型/枚举越界/边界载荷并评估处理器错误处理合规率。

- Homepage: <https://superai.fan/plugins/tool-arg-fuzz-qa>
- License: MIT

## Features / 核心功能

- **Comprehensive Test Synthesis**: Builds deterministic baseline valid, missing-required, wrong-type, null-injection, enum-invalid, string-length edge, numeric min/max boundary, and unexpected-property payloads.
  **全覆盖用例合成**：确定性生成合法基线、缺失必填、类型错误、空值、枚举越界、长度边界、数值极值与多余字段用例。
- **Suite Expansion**: Generates organized test suites across an entire `TOOL_SPEC` catalog with per-category counts.
  **批量套件生成**：一次覆盖整组 MCP 工具声明并统计各类用例分布。
- **Compliance Scoring**: Evaluates actual handler outcome records (`{"case_id", "ok", "error"}`) against expected validity and catches silent accepts or unhandled crashes.
  **合规评分**：比对处理器真实返回与预期结果，识别漏拦的非法入参或异常崩溃。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_cases_for_tool` | Synthesize valid, boundary, and negative QA argument cases for a single tool spec. |
| `generate_suite` | Synthesize boundary and negative QA cases for an entire `TOOL_SPEC` list. |
| `evaluate_compliance` | Score handler outcome reports against generated QA expectations. |
| `summarize_coverage` | Summarize parameter types, constraints, and expected negative coverage of a `TOOL_SPEC`. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_arg_fuzz_qa --list-tools
python -m src.tool_arg_fuzz_qa --tool generate_cases_for_tool --args '{"tool_spec": {"name": "search", "inputSchema": {"type": "object", "properties": {"q": {"type": "string", "minLength": 1}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "required": ["q"]}}}'
```

## Python API Example / Python 调用示例

```python
from src.tool_arg_fuzz_qa import handle_tool

spec = {"name": "ping", "inputSchema": {"type": "object", "properties": {"host": {"type": "string"}}, "required": ["host"]}}
out = handle_tool("generate_cases_for_tool", {"tool_spec": spec})
print(out["ok"], out["result"]["case_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
