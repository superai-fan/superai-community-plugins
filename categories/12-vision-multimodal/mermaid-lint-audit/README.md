# Mermaid Diagram Linter & Auditor / Mermaid 图表语法审查与指标分析

Pure-Python 3.12 stdlib Mermaid diagram parser, static linter, complexity analyzer, and safe auto-fixer with zero external dependencies and zero network calls.
纯 Python 3.12 标准库 Mermaid 图表解析、静态检查与复杂度分析插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/mermaid-lint-audit>
- License: MIT

## Features / 核心功能

- **Multi-Diagram Support**: Handles `flowchart`/`graph`, `sequenceDiagram`, `stateDiagram-v2`, and `erDiagram`.
  **多图表支持**：支持流程图、时序图、状态图与实体关系图。
- **Static Syntax Linting**: Detects unbalanced `subgraph`/control blocks, unquoted special characters in labels, unsafe inline HTML tags, duplicate IDs, and malformed arrows.
  **静态语法审查**：检测未闭合块、未加引号的特殊字符标签、危险内联 HTML、重复 ID 与异常箭头。
- **Metrics & Cycle Detection**: Computes node/edge counts, max degree, isolated nodes, cycle presence, and readability scores.
  **指标与环路检测**：统计节点/边数量、最大度数、孤立节点、环路存在性与可读性评分。
- **Safe Auto-Fixes**: Suggests and applies deterministic fixes for unquoted labels, missing `end` statements, and unsafe tags.
  **安全自动修复**：生成确定性的修复建议与修复后源码。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_diagram_type` | Detect Mermaid diagram type, direction, and line stats. |
| `lint_mermaid` | Run syntax, block-balance, quoting, and readability lint rules. |
| `analyze_metrics` | Extract node/edge metrics, degrees, isolated nodes, and cycles. |
| `suggest_fixes` | Produce safe auto-fix patches and repaired Mermaid source. |
| `extract_outline` | Extract structured JSON outline of nodes, edges, and blocks. |

## CLI Usage / 命令行用法

```bash
python -m src.mermaid_lint_audit --list-tools
python -m src.mermaid_lint_audit --tool lint_mermaid --args '{"source":"flowchart TD\nA[Start] --> B[End]"}'
```

## Python API Example / Python 调用示例

```python
from src.mermaid_lint_audit import handle_tool

out = handle_tool("lint_mermaid", {"source": "flowchart LR\n  A[Init] --> B[Done]"})
print(out["ok"], out["result"]["valid"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
