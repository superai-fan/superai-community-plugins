# Makefile Dependency Graph Linter / Makefile 依赖图与规范审计器

Pure-Python 3.12 stdlib offline Makefile parser, dependency DAG analyzer, linter, and execution-plan generator.
纯 Python 3.12 标准库离线 Makefile 解析、依赖 DAG 分析、规范审计与执行计划生成插件。

- Homepage: <https://superai.fan/plugins/makefile-graph-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Target & Variable Parser**: Parses rules, prerequisites, order-only deps (`|`), recipes, line continuations, `.PHONY` declarations, and variable assignments (`=`, `:=`, `?=`, `+=`).
  **规则与变量解析**：支持普通/仅顺序依赖、配方行、续行符、`.PHONY` 与变量定义解析。
- **DAG & Execution Planner**: Computes deterministic topological execution order for any target and detects circular target dependencies.
  **DAG 与执行顺序**：生成指定目标的构建拓扑序列并识别循环依赖。
- **Makefile Lint Rules (`MK001`–`MK006`)**: Flags circular deps, duplicate target rules, common task names missing `.PHONY`, unused variables, undefined variable references, and spaces-instead-of-tabs recipe lines.
  **规范检查**：检测循环依赖、重复目标、缺失 `.PHONY`、未使用/未定义变量与缩进错误。
- **Mermaid Export**: Renders target dependency graphs as Mermaid `flowchart LR` diagrams.
  **图导出**：输出可直接渲染的 Mermaid 依赖图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_makefile` | Parse targets, prerequisites, recipes, `.PHONY` targets, and variables. |
| `lint_makefile` | Check rules `MK001`–`MK006` and return score, grade, and findings. |
| `plan_execution` | Compute topological execution order for a target (default: first target). |
| `find_cycles` | Detect circular dependencies among Makefile targets. |
| `export_mermaid` | Export the target dependency graph as a Mermaid `flowchart LR` diagram. |

## CLI Usage / 命令行用法

```bash
python -m src.makefile_graph_lint --list-tools
python -m src.makefile_graph_lint --tool lint_makefile --args '{"content": "test:\n\tpytest -q\n"}'
```

## Python API Example / Python 调用示例

```python
from src.makefile_graph_lint import handle_tool

out = handle_tool("plan_execution", {"content": "all: build test\nbuild:\n\tpython -m build\ntest:\n\tpytest\n", "target": "all"})
print(out["ok"], out["result"]["execution_order"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
