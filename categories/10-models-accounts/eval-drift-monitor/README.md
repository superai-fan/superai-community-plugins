# Eval Drift Change Detector / 评测指标漂移监测器

Pure-Python 3.12 stdlib benchmark score time-series drift detector combining CUSUM, rolling z-shift, and Page-Hinkley change-point detection with tag-sliced regression verdicts.
纯 Python 3.12 标准库评测基准时间序列漂移检测器，融合 CUSUM、滑动 z-score 与 Page-Hinkley 变点检测并支持标签切片回滚判定。

- Homepage: <https://superai.fan/plugins/eval-drift-monitor>
- License: MIT

## Features / 核心功能

- **CUSUM Change-Point Detection**: Detects sustained upward or downward shifts against baseline mean and standard deviation using configurable slack (`k`) and threshold (`h`).
  **CUSUM 累积和变点检测**：基于基线均值与标准差识别持续性偏移。
- **Page-Hinkley Drift Test**: Tracks cumulative deviations from the running mean to catch gradual regressions across sequential eval runs.
  **Page-Hinkley 渐变检测**：追踪相对滑动均值的累积偏差以捕捉缓慢退化。
- **Rolling Z-Shift Detection**: Compares each recent window against the preceding reference window for sudden drops.
  **滑动 z-score 偏移**：对比当前窗口与前序基线窗口识别骤降。
- **Tag-Sliced Regression Audit**: Evaluates regression deltas across task slices/tags and produces actionable `keep`, `investigate`, or `rollback` verdicts.
  **标签切片回归审计**：按任务标签维度定位退化并输出保留/排查/回滚建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_drift` | Run combined CUSUM, Page-Hinkley, and rolling z-shift drift analysis on a score series. |
| `cusum_test` | Compute one/two-sided CUSUM statistics and first alarm index. |
| `page_hinkley_test` | Run sequential Page-Hinkley change-point detection on a numeric series. |
| `slice_regression_audit` | Compare baseline vs candidate scores across labeled task slices and emit verdict. |

## CLI Usage / 命令行用法

```bash
python -m src.eval_drift_monitor --list-tools
python -m src.eval_drift_monitor --tool detect_drift --args '{"scores": [0.91, 0.90, 0.92, 0.89, 0.72, 0.70, 0.69], "baseline_count": 4}'
```

## Python API Example / Python 调用示例

```python
from src.eval_drift_monitor import handle_tool

out = handle_tool("detect_drift", {"scores": [0.9, 0.91, 0.89, 0.9, 0.7, 0.68, 0.71], "baseline_count": 4})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
