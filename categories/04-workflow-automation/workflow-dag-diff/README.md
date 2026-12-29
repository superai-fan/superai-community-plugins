# Workflow DAG Revision Differ / 工作流 DAG 版本差异分析器

Pure-Python 3.12 stdlib workflow DAG revision differ comparing v1 and v2 step graphs, critical-path deltas, serialization regressions, and in-flight compatibility.
纯 Python 3.12 标准库工作流 DAG 版本差异分析器，支持步骤与边变更对比、关键路径差值、串行化退化识别及运行中兼容性判定。

- Homepage: <https://superai.fan/plugins/workflow-dag-diff>
- License: MIT

## Features / 核心功能

- **Structural Node & Edge Diff**: Pinpoints added, removed, duration-changed steps, and added/removed dependency edges.
  **节点与边结构对比**：精准定位增删节点、耗时变动与新增/移除的依赖边。
- **Critical-Path Delta**: Recomputes CPM duration and critical path on both revisions to highlight new and resolved bottlenecks.
  **关键路径增量分析**：重算新旧版本 CPM 工期并标记新增与消除的关键瓶颈。
- **Serialization Regression Detector**: Flags parallel step pairs turned sequential and maximum-width shrinkage.
  **串行化退化检测**：识别丧失并行性的步骤与最大并行宽度收缩。
- **Backward-Compatibility Verdict**: Checks whether in-flight v1 runs can safely resume on v2 definitions.
  **在途运行兼容性评估**：校验 v1 检查点是否可安全在 v2 拓扑上继续执行。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_dag_structure` | Compare nodes, edges, and durations between v1 and v2 DAGs. |
| `compare_critical_paths` | Recompute CPM durations and critical-path node changes. |
| `detect_serialization_regressions` | Detect newly serialized edges and wave-width reductions. |
| `check_backward_compat` | Check whether in-flight v1 executions can safely resume on v2. |
| `emit_dag_diff_report` | Generate a combined JSON and Markdown DAG revision report. |

## CLI Usage / 命令行用法

```bash
python -m src.workflow_dag_diff --list-tools
python -m src.workflow_dag_diff --tool diff_dag_structure --args '{"v1_steps": [{"id": "a", "duration": 2}], "v2_steps": [{"id": "a", "duration": 2}, {"id": "b", "duration": 3, "depends_on": ["a"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.workflow_dag_diff import handle_tool

v1 = [{"id": "build", "duration": 5}, {"id": "test", "duration": 4}]
v2 = [{"id": "build", "duration": 5}, {"id": "test", "duration": 4, "depends_on": ["build"]}]
out = handle_tool("compare_critical_paths", {"v1_steps": v1, "v2_steps": v2})
print(out["ok"], out["result"]["duration_delta"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
