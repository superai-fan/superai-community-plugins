# DAG Pipeline Runner (`dag-pipeline-runner`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library DAG workflow engine supporting topological sorting, cycle detection, safe declarative conditional branching, retries, trace export, and Mermaid flowchart generation.

**中文：** 纯 Python 3.12 标准库多步骤 DAG 流水线引擎，支持拓扑排序、循环依赖检测、安全声明式条件分支、失败重试、执行追踪导出与 Mermaid 流程图渲染。

## Features / 核心特性

- Kahn topological sort producing parallelizable execution layers
- Explicit cycle detection returning involved cycle nodes
- Structured condition evaluation (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `contains`, `exists`, `and`, `or`, `not`)
- Pluggable Python handler registry with built-in safe actions
- Mermaid flowchart export annotated with run statuses
- 可并行分层拓扑排序与环检测
- 安全无代码执行的声明式条件引擎
- 内置安全动作与可扩展处理器注册表
- 支持追踪导出与 Mermaid 流程图可视化

## MCP / DSH / SuperAI Tools

| Tool | Description |
|------|-------------|
| `validate_dag` | Validate graph nodes/edges, detect cycles, and return topological layers. |
| `run_dag` | Execute a DAG pipeline with conditions, retries, and trace export. |
| `export_dag_mermaid` | Export the DAG definition and optional execution statuses as Mermaid syntax. |

## CLI Usage / 命令行使用

```bash
python src/dag_pipeline_runner.py --list-tools
python src/dag_pipeline_runner.py --tool validate_dag --args '{"nodes": [{"id": "a"}, {"id": "b", "deps": ["a"]}]}'
```

## Python API Example

```python
from dag_pipeline_runner import handle_tool

res = handle_tool("run_dag", {"nodes": [{"id": "init", "action": "set_value", "params": {"value": {"score": 90}}}]})
print(res)
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
