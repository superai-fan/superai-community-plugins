# HyperLogLog Sketch / HyperLogLog 与 Count-Min 概率草图器

Pure-Python 3.12 stdlib HyperLogLog cardinality and Count-Min Sketch heavy-hitter toolkit.
纯 Python 3.12 标准库离线 HyperLogLog 基数估计与 Count-Min Sketch 热点频次工具包。

- Homepage: <https://superai.fan/plugins/hyperloglog-sketch>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **HyperLogLog Cardinality**: Estimates distinct item counts with configurable precision `p`, small-range linear counting correction, standard error bounds, and lossless register merging.
  **HyperLogLog 基数估计**：支持可配精度 `p`、小范围线性计数修正、标准误差界与无损寄存器合并。
- **Count-Min Sketch Heavy-Hitters**: Estimates point frequencies with provable `(epsilon, delta)` over-estimation bounds and surfaces top heavy hitters.
  **Count-Min 热点追踪**：按 `(epsilon, delta)` 误差界估算频次并提取高频热点项。
- **Sketch Merging**: Combines distributed HyperLogLog registers (elementwise max) and Count-Min matrices (elementwise sum) across shards.
  **分布式草图合并**：支持跨分片合并 HLL 寄存器与 CMS 计数矩阵。
- **Exact Memory Comparison**: Contrasts sketch register bytes against Python exact set/counter footprints.
  **精确内存对比**：直观对比概率草图与精确集合/计数器的字节占用。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `hll_estimate` | Build a HyperLogLog sketch, estimate cardinality, error bounds, and exact comparison. |
| `hll_merge` | Merge multiple serialized HyperLogLog register arrays and estimate union cardinality. |
| `cms_heavy_hitters` | Run Count-Min Sketch over a stream and return estimated counts for top items. |
| `cms_merge` | Merge multiple Count-Min Sketch matrices and query candidate items. |
| `sketch_sizing` | Recommend HLL precision `p` and CMS `(width, depth)` for target error and byte budgets. |

## CLI Usage / 命令行用法

```bash
python -m src.hyperloglog_sketch --list-tools
python -m src.hyperloglog_sketch --tool sketch_sizing --args '{"target_rel_error": 0.02, "cms_epsilon": 0.005, "cms_delta": 0.01}'
```

## Python API Example / Python 调用示例

```python
from src.hyperloglog_sketch import handle_tool

out = handle_tool("hll_estimate", {"items": [f"k-{i % 50}" for i in range(200)], "precision": 10})
print(out["ok"], out["result"]["estimate"], out["result"]["exact_cardinality"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
