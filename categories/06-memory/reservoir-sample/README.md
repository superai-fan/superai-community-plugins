# Reservoir Sample / 流式蓄水池与分层采样器

Pure-Python 3.12 stdlib streaming Reservoir Sampling, Stratified Sampling, and drift checks.
纯 Python 3.12 标准库离线流式蓄水池采样、分层抽样与分布漂移检测插件。

- Homepage: <https://superai.fan/plugins/reservoir-sample>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Algorithm R & Weighted A-Res**: Deterministic seeded uniform and importance-weighted reservoir sampling for fixed-budget memory retention.
  **Algorithm R 与加权 A-Res**：支持等权与加权流式蓄水池采样，在固定预算内代表性留存记录。
- **Stratified Sampling**: Allocates sample quotas proportionally or uniformly across strata labels so minority categories remain represented.
  **分层抽样**：按标签分层执行比例或均衡配额抽样，保护小众类别覆盖率。
- **Frequency Summary & KS-Lite Drift**: Compares full/baseline vs sample/incoming distributions using KS-lite max-CDF delta and TVD.
  **频次摘要与漂移检测**：通过 KS-lite 累计分布差值与总变差距离评估采样代表性。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `algorithm_r` | Draw a deterministic uniform reservoir sample of size `k` using Algorithm R. |
| `weighted_ares` | Draw a weighted reservoir sample using Algorithm A-Res (`u ** (1 / w)`). |
| `stratified_sample` | Draw a proportional or balanced stratified sample across a grouping key. |
| `frequency_summary` | Compute value frequencies, entropy, and coverage ratios for a dataset or sample. |
| `check_drift` | Compare baseline vs sample distributions using KS-lite statistic and TVD. |

## CLI Usage / 命令行用法

```bash
python -m src.reservoir_sample --list-tools
python -m src.reservoir_sample --tool algorithm_r --args '{"items": [1, 2, 3, 4, 5, 6], "k": 3, "seed": 42}'
```

## Python API Example / Python 调用示例

```python
from src.reservoir_sample import handle_tool

out = handle_tool("algorithm_r", {"items": list(range(100)), "k": 10, "seed": 7})
print(out["ok"], len(out["result"]["sample"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
