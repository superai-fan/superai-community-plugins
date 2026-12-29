# Task Decomp Tree (`superai-task-decomp-tree`)

Pure-Python 3.12 standard-library HTN goal-to-subtask decomposition tree builder, dependency validator, and diagram exporter.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Builds hierarchical HTN task trees from flat task definitions with rolled-up effort estimates.
- Detects duplicate IDs, missing parent links (orphans), missing dependencies, and dependency/hierarchy cycles.
- Computes critical path, earliest/latest start & finish times, and slack for acyclic task graphs.
- Exports clean Markdown outlines and Mermaid `flowchart` diagrams.

## 功能特点（中文）

- 从扁平任务定义构建层次化 HTN 分解树，并自动向上汇总子树工时。
- 自动检测重复 ID、孤儿父节点、缺失依赖及依赖/层级循环引用。
- 面向无环任务图计算关键路径、最早/最晚起止时间及松弛时间（slack）。
- 导出清晰的 Markdown 大纲与 Mermaid `flowchart` 流程图。

## Tools

| Tool | Description |
| --- | --- |
| `build_task_tree` | Validate an HTN task list, compute rollups and critical path, and export Markdown + Mermaid. |
| `compute_critical_path` | Run CPM scheduling (ES/EF/LS/LF/slack) across tasks and their dependencies. |
| `export_tree_diagrams` | Render a task tree as Markdown outline and Mermaid flowchart (`TD` or `LR`). |

## CLI Usage

```bash
python src/task_decomp_tree.py --list-tools
python src/task_decomp_tree.py --tool build_task_tree --args '{"goal": "Ship v1", "tasks": []}'
```
