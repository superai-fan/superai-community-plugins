# Tool Doc Drift Checker / 工具规范与文档漂移检测器

Pure-Python 3.12 stdlib detector comparing plugin `TOOL_SPEC` schemas against Markdown tool tables and `--tool ... --args ...` CLI examples.
纯 Python 3.12 标准库离线检测工具，比对插件 `TOOL_SPEC` 契约与文档工具表、命令行示例之间的一致性与参数漂移。

- Homepage: <https://superai.fan/plugins/tool-doc-drift-chk>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Document Tool Extraction**: Parse Markdown tool tables and `--tool <name> --args '<json>'` CLI invocations from README/SKILL docs.
  **文档工具提取**：提取 Markdown 工具表条目与命令行示例调用。
- **Spec-vs-Docs Diff**: Spot undocumented tools, stale table rows, stale CLI examples, and missing descriptions.
  **契约与文档差异**：识别未文档化工具、过时表项、无效 CLI 示例及描述缺失。
- **CLI Example Parameter Validation**: Parse JSON payloads inside documented CLI examples and check required keys and unknown params against `inputSchema`.
  **示例参数校验**：校验文档 CLI 示例中的必填参数与未知参数。
- **Sync Score & Table Generator**: Compute a 0–100 sync score (`A`–`F`) and render a canonical Markdown tool table directly from `TOOL_SPEC`.
  **同步评分与表格生成**：输出 0–100 同步分值及由 `TOOL_SPEC` 自动生成的标准工具表。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_doc_tool_mentions` | Extract documented tool rows and CLI examples from Markdown. |
| `diff_spec_vs_docs` | Compare `TOOL_SPEC` tool names against Markdown table and CLI mentions. |
| `check_example_param_drift` | Validate JSON payloads in `--tool ... --args` doc examples against `inputSchema`. |
| `compute_doc_sync_score` | Compute weighted 0–100 documentation synchronization score and grade. |
| `generate_tool_table_markdown` | Generate a canonical Markdown tool table directly from `TOOL_SPEC`. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_doc_drift_chk --list-tools
python -m src.tool_doc_drift_chk --tool extract_doc_tool_mentions --args '{"markdown": "| `ping` | Check status. |\n"}'
```

## Python API Example / Python 调用示例

```python
from src.tool_doc_drift_chk import handle_tool, TOOL_SPEC

out = handle_tool("generate_tool_table_markdown", {"tool_spec": TOOL_SPEC})
print(out["ok"], out["result"]["tool_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
