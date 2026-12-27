# Bipartite Match & DM / 二分图最大匹配与分解工具

Pure-Python bipartite graph matching and structural decomposition toolkit implementing Hopcroft-Karp maximum-cardinality matching, König's minimum vertex cover & maximum independent set, Dulmage-Mendelsohn decomposition (`under`, `well`, `over`), and Hall's marriage theorem witness verification.

纯 Python 二分图匹配与结构分解工具箱，实现 Hopcroft-Karp 最大基数匹配、König 最小点覆盖与最大独立集、Dulmage-Mendelsohn 规范分解（欠约束/适定/过约束）以及 Hall 婚姻定理亏损子集验证。

## Features / 核心功能

- **Hopcroft-Karp (`hopcroft_karp`)**: O(E √V) maximum-cardinality bipartite matching returning matched pairs, unmatched nodes, BFS phase count, and perfection flag.
- **Min Vertex Cover (`min_vertex_cover`)**: Construct exact König minimum vertex cover and complementary maximum independent set via alternating reachability from unmatched left vertices.
- **Dulmage-Mendelsohn (`dulmage_mendelsohn`)**: Partition vertices into coarse under-constrained (`U`), well-constrained (`W`), and over-constrained (`O`) blocks.
- **Hall's Marriage Check (`hall_check`)**: Test whether all left vertices can be matched and emit a minimal violating witness set `S` with `|N(S)| < |S|` if not.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `hopcroft_karp` | Maximum-cardinality bipartite matching | Hopcroft-Karp 二分图最大基数匹配 |
| `min_vertex_cover` | König min vertex cover & max independent set | König 最小点覆盖与最大独立集 |
| `dulmage_mendelsohn` | Coarse DM under/well/over block decomposition | Dulmage-Mendelsohn 欠/适/过约束分解 |
| `hall_check` | Verify Hall's condition or return violating witness | 判定 Hall 婚姻定理并返回违例见证集 |

## CLI Usage / 命令行用法

```bash
python -m src.bipartite_match --list-tools
python -m src.bipartite_match --tool hopcroft_karp --args '{"left":["u1","u2"],"right":["v1","v2"],"edges":[["u1","v1"],["u1","v2"],["u2","v1"]]}'
```

## Python API Example / Python 调用示例

```python
from src.bipartite_match import handle_tool

res = handle_tool("min_vertex_cover", {"left": ["a", "b"], "right": ["x", "y"], "edges": [["a", "x"], ["b", "x"]]})
print(res["result"]["cover_size"])  # 1
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
