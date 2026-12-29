# Web Performance Budget Gate / 前端性能预算门禁

Pure-Python 3.12 stdlib Core Web Vitals evaluator and frontend asset budget CI gate.
纯 Python 3.12 标准库 Core Web Vitals 评估与前端资源预算门禁插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Core Web Vitals Scoring**: Evaluates `LCP`, `INP`, `CLS`, `FCP`, `TTFB`, and `TBT` against mobile and desktop thresholds with weighted scoring.
  **Core Web Vitals 评分**：按桌面与移动端阈值评估 `LCP`、`INP`、`CLS`、`FCP`、`TTFB` 与 `TBT` 并计算加权得分。
- **Asset Budget Enforcement**: Validates document, script, stylesheet, image, font, third-party, and total byte/request budgets with utilization percentages.
  **资源预算检查**：校验各类静态资源体积与请求数上限，输出利用率与超标项。
- **Combined Gate & Top-3 Levers**: Merges CWV and asset budgets into a `pass`/`warn`/`fail` gate verdict with the top 3 highest-impact optimization actions.
  **联合门禁与优化杠杆**：输出综合 `pass`/`warn`/`fail` 判定与收益最高的 3 项优化建议。
- **Baseline Regression Diff**: Compares baseline vs candidate runs to catch metric and bundle regressions above threshold.
  **基线回归对比**：比对基线与候选指标，识别超出阈值的性能与体积回归。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_cwv` | Score Core Web Vitals metrics for mobile or desktop devices. |
| `check_asset_budget` | Check asset bytes and request counts against custom or preset budgets. |
| `evaluate_perf_gate` | Run combined CWV + asset budget gate with top-3 optimization levers. |
| `diff_budget_baseline` | Diff baseline and candidate performance metrics for regressions. |
| `suggest_budget_preset` | Recommend a budget preset for site profile and network tier. |

## CLI Usage / 命令行用法

```bash
python -m src.web_perf_budget --list-tools
python -m src.web_perf_budget --tool evaluate_cwv --args '{"metrics": {"lcp_ms": 2100, "inp_ms": 140, "cls": 0.05}}'
```

## Python API Example / Python 调用示例

```python
from src.web_perf_budget import handle_tool

out = handle_tool("evaluate_cwv", {"metrics": {"lcp_ms": 2200, "inp_ms": 150, "cls": 0.04, "ttfb_ms": 500}})
print(out["ok"], out["result"]["overall_rating"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
