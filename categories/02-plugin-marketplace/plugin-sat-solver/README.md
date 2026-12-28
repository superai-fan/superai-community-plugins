# Plugin SAT Solver / 插件安装约束求解器

Pure-Python DPLL SAT/constraint solver for plugin installation resolution. Zero external dependencies, zero network calls.

纯 Python DPLL SAT/约束求解器，用于插件特性、平台要求与互斥冲突的安装集合求解，零网络请求。

## Features / 核心功能

- Pure-Python DPLL solver with unit propagation and pure-literal elimination.
- Encodes `required`, `requires` (with OR-groups), `conflicts` (mutual exclusion), `platform` compatibility, and `forbidden` rules into CNF clauses.
- Extracts minimal unsatisfiable cores to explain why requested plugins conflict.
- Computes minimal install/remove change sets relative to an existing installed plugin set.
- Checks solvability across multiple target platforms and renders Markdown resolution plans.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_install_constraints` | Find a satisfying plugin install set using DPLL SAT solving. | 使用 DPLL SAT 求解满足所有约束的插件安装集合。 |
| `explain_unsat_conflicts` | Extract a minimal unsatisfiable conflict core for failed resolutions. | 提取最小不可满足冲突核心以解释安装失败原因。 |
| `compute_minimal_changes` | Find a valid install set minimizing changes from the current state. | 计算相对当前已安装集合变更最少的合法方案。 |
| `check_platform_matrix` | Test install solvability across a list of target platforms. | 在多个目标平台上批量校验安装方案可解性。 |
| `render_resolution_report` | Render a Markdown resolution plan or UNSAT conflict report. | 输出 Markdown 格式的求解方案或冲突报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sat_solver --list-tools
python -m src.plugin_sat_solver --tool solve_install_constraints --args '{"plugins": [{"id": "a", "requires": ["b"]}, {"id": "b"}], "required": ["a"]}'
```

## Python API / Python 调用示例

```python
from src.plugin_sat_solver import handle_tool

res = handle_tool(
    "solve_install_constraints",
    {
        "plugins": [
            {"id": "web-kit", "requires": [["auth-a", "auth-b"]]},
            {"id": "auth-a", "conflicts": ["auth-b"]},
            {"id": "auth-b"},
        ],
        "required": ["web-kit"],
    },
)
print(res["ok"], res["result"]["selected"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
