# SAT & 2-SAT Solver Lite / 布尔可满足性 SAT 求解器

Pure-Python Boolean satisfiability toolkit featuring linear-time 2-SAT (Kosaraju SCC over implication graphs), Horn-SAT unit propagation, general CNF DPLL with unit propagation & pure-literal elimination, DIMACS CNF parsing, and greedy MAX-SAT local search.

纯 Python 布尔可满足性（SAT）求解工具箱，提供线性时间 2-SAT（蕴含图 Kosaraju 强连通分量）、Horn-SAT 单元传播、支持 DIMACS 格式的通用 DPLL 求解器，以及贪心局部搜索 MAX-SAT 验证。

## Features / 核心功能

- **2-SAT (`solve_2sat`)**: Builds the `2n`-vertex implication graph, computes SCCs via iterative Kosaraju, checks contradiction pairs, and extracts a verified assignment.
- **Horn-SAT (`solve_horn_sat`)**: Validates Horn clause structure (at most one positive literal per clause) and solves in linear time via unit propagation.
- **General DPLL CNF (`solve_cnf`)**: Parses integer clause lists or `DIMACS` text, runs unit propagation + pure-literal elimination + backtracking, reporting decisions and conflicts.
- **MAX-SAT Greedy (`maxsat_greedy`)**: Finds a high-satisfaction assignment using greedy polarity initialization plus 1-flip local search (supports clause weights).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_2sat` | Linear-time 2-SAT solver via Kosaraju SCCs | 基于 Kosaraju 强连通分量的线性 2-SAT |
| `solve_horn_sat` | Linear-time Horn-SAT via unit propagation | 基于单元传播的线性 Horn-SAT 求解 |
| `solve_cnf` | General DPLL CNF solver with DIMACS parser | 支持 DIMACS 解析的通用 DPLL 求解器 |
| `maxsat_greedy` | Greedy + 1-flip local search MAX-SAT solver | 贪心与单翻转局部搜索 MAX-SAT |

## CLI Usage / 命令行用法

```bash
python -m src.sat_cdcl_lite --list-tools
python -m src.sat_cdcl_lite --tool solve_2sat --args '{"clauses": [[1,2],[-1,2],[-2,1]]}'
```

## Python API Example / Python 调用示例

```python
from src.sat_cdcl_lite import handle_tool

res = handle_tool("solve_cnf", {"dimacs": "p cnf 3 3\n1 2 0\n-1 3 0\n-2 -3 0\n"})
print(res["result"]["satisfiable"], res["result"]["assignment"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
