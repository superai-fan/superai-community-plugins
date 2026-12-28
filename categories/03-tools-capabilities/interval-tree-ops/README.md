# Interval Tree Ops / 区间树集合运算工具

Pure-Python interval algebra and sweep-line toolkit for merging, intersecting, subtracting, and complementing numeric intervals, computing peak concurrency windows, and discovering free calendar gaps.

纯 Python 区间集合运算与扫描线分析工具箱，提供区间合并、交集、差集、补集、并发峰值窗口检测以及日程空闲间隙查找。

## Features / 核心功能

- **Merge (`merge_intervals`)**: Coalesce overlapping (and optionally touching) intervals, reporting merged count, total coverage, and overall span.
- **Intersect (`intersect_intervals`)**: Compute exact intersection between two interval sets (`A ∩ B`) and total overlap length.
- **Subtract & Complement (`subtract_intervals`)**: Compute set difference (`A \ B`), or complement of `B` within a `[start, end]` domain.
- **Peak Concurrency (`peak_concurrency`)**: Sweep-line timeline returning max simultaneous overlap, all peak windows, and weighted interval area.
- **Find Gaps (`find_gaps`)**: Discover free slots inside `[window_start, window_end]` meeting a minimum gap duration filter.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `merge_intervals` | Merge overlapping or touching intervals | 合并重叠或相邻区间并统计覆盖率 |
| `intersect_intervals` | Compute intersection of two interval sets | 计算两组区间的交集与重叠总长度 |
| `subtract_intervals` | Compute set difference A \ B or complement | 计算区间差集 A \ B 或指定域补集 |
| `peak_concurrency` | Sweep-line peak overlap count and windows | 扫描线计算最大并发数与峰值时段 |
| `find_gaps` | Find free gaps inside a target window | 在目标时间窗内查找满足最小时长的空闲槽位 |

## CLI Usage / 命令行用法

```bash
python -m src.interval_tree_ops --list-tools
python -m src.interval_tree_ops --tool merge_intervals --args '{"intervals": [[1,4],[3,6],[8,10]]}'
```

## Python API Example / Python 调用示例

```python
from src.interval_tree_ops import handle_tool

res = handle_tool("peak_concurrency", {"intervals": [[0, 5], [2, 7], [4, 6], [8, 9]]})
print(res["result"]["peak"])  # 3
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
