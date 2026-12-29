# MCP Tool Spec Optimizer / 工具描述清晰度优化器

Pure-Python 3.12 stdlib linter and rewriter for MCP `TOOL_SPEC` definitions: flags vague descriptions, verbose token bloat, missing type/enum hints, and cross-tool lexical confusion.
纯 Python 3.12 标准库 MCP `TOOL_SPEC` 描述与参数清晰度检查器，检测模糊措辞、冗余 Token 膨胀、缺失类型/枚举提示与跨工具混淆并输出精简改写。

- Homepage: <https://superai.fan/plugins/tool-desc-optimizer>
- License: MIT

## Features / 核心功能

- **Clarity & Schema Lint**: Checks tool description length, vague filler verbs (`handle`, `do`, `misc`, `stuff`), missing `inputSchema` types, missing property descriptions, and undeclared `required` references.
  **清晰度与 Schema 检查**：识别模糊动词、过短或过长描述、缺失参数类型与描述、未定义的 `required` 字段。
- **Cross-Tool Confusion Matrix**: Computes pairwise Jaccard lexical overlap across tool names and descriptions to catch ambiguous collisions that mislead LLM tool selection.
  **跨工具混淆矩阵**：计算工具名与描述的两两词法重叠率，防止模型误选工具。
- **Token-Saving Rewrites**: Strips filler lead-ins (`This tool allows you to...`, `Use this tool when...`) and collapses verbose phrasing while preserving action verbs and constraints.
  **精简改写与 Token 节省**：移除套话与冗余前缀，估算可节省的提示词 Token。
- **Budget Telemetry**: Calculates total schema token footprint for an entire MCP server catalog.
  **预算统计**：统计整组工具声明的 Token 占用与平均得分。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_tool_specs` | Lint a list of MCP `TOOL_SPEC` entries for clarity, schema completeness, and token bloat. |
| `detect_tool_confusion` | Compute pairwise lexical overlap across tools and flag high-confusion pairs. |
| `tighten_description` | Rewrite a verbose tool description into a tighter token-saving form with diff stats. |
| `estimate_spec_tokens` | Estimate total and per-tool Token footprint of a `TOOL_SPEC` catalog. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_desc_optimizer --list-tools
python -m src.tool_desc_optimizer --tool tighten_description --args '{"text": "This tool allows you to easily search for documents in order to answer questions."}'
```

## Python API Example / Python 调用示例

```python
from src.tool_desc_optimizer import handle_tool

out = handle_tool(
    "audit_tool_specs",
    {"tools": [{"name": "get_user", "description": "Fetch user profile by ID.", "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "description": "User ID."}}, "required": ["id"]}}]},
)
print(out["ok"], out["result"]["avg_quality_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
