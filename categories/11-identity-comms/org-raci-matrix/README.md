# Org RACI Matrix Validator / 组织 RACI 权责矩阵分析器

Pure-Python 3.12 stdlib validator, workload balancer, revision differ, and Markdown/CSV exporter for RACI responsibility matrices.
纯 Python 3.12 标准库 RACI 权责矩阵校验、负载分析、版本对比、重平衡建议与 Markdown/CSV 导出工具。

- Homepage: <https://superai.fan/plugins/org-raci-matrix>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Invariant Validation**: Enforces exactly one Accountable (`A`) and at least one Responsible (`R`) per task, flags orphan tasks, invalid codes, unused roles, and overloaded owners.
  **约束校验**：确保每项任务有且仅有一位 `A` 且至少有一位 `R`，识别孤儿任务、非法标记、闲置角色与过载瓶颈。
- **Workload & Bottleneck Analytics**: Calculates weighted per-role R/A/C/I loads, mean/std dispersion, bottleneck share alerts, and single-point-of-failure tasks.
  **负载与瓶颈分析**：统计各角色加权 R/A/C/I 负载、均值/标准差离散度与单点风险任务。
- **Revision Diffing**: Compares two matrix snapshots to highlight added/removed roles and tasks, cell-level transitions, and accountability (`A`) ownership transfers.
  **版本差异对比**：对比两版矩阵快照，识别角色与任务增删、单元格变更及最终责任人（`A`）转移。
- **Rebalancing & Clean Exports**: Generates actionable rebalancing steps and exports clean Markdown or RFC-4180 CSV tables with optional summary rows.
  **重平衡建议与导出**：输出可执行重平衡建议并导出带汇总行的 Markdown 或 CSV 表格。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_matrix` | Validate RACI invariants, orphan tasks, unused roles, and overload thresholds. |
| `analyze_workload` | Compute per-role weighted load scores, dispersion metrics, and bottlenecks. |
| `diff_matrices` | Diff two RACI matrix revisions including accountability transfers. |
| `suggest_rebalancing` | Propose concrete reassignments to fix invariants and reduce role overload. |
| `export_matrix` | Export a RACI matrix as a clean Markdown or CSV table. |

## CLI Usage / 命令行用法

```bash
python -m src.org_raci_matrix --list-tools
python -m src.org_raci_matrix --tool validate_matrix --args '{"roles": ["PM", "Eng"], "tasks": [{"id": "T1", "name": "Spec", "assignments": {"PM": "A", "Eng": "R"}}]}'
```

## Python API Example / Python 调用示例

```python
from src.org_raci_matrix import handle_tool

out = handle_tool(
    "export_matrix",
    {"roles": ["PM", "Eng"], "tasks": [{"id": "T1", "name": "Spec", "assignments": {"PM": "A", "Eng": "R"}}], "fmt": "markdown"},
)
print(out["ok"], "\n" + out["result"]["content"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
