# JUnit & Pytest Trend Comparator / JUnit/Pytest 多轮趋势对比器

Pure-Python 3.12 stdlib offline CI trend comparator across JUnit XML and pytest JSON reports.
纯 Python 3.12 标准库离线多轮 CI 测试报告趋势对比与发布门禁判定插件。

- Homepage: <https://superai.fan/plugins/junit-trend-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe JUnit XML & Pytest JSON Parsing**: Parses `<testsuites>`/`<testsuite>` (rejecting `<!DOCTYPE`/`<!ENTITY`) and pytest JSON reports into normalized run records.
  **安全多格式解析**：离线安全解析 JUnit XML 与 pytest JSON 报告。
- **Baseline vs Candidate Diff**: Identifies newly broken, newly fixed, persistent failures, added/removed tests, and duration regressions.
  **基线与候选对比**：定位新增失败、修复用例、持续失败、增删测试及耗时回退。
- **Multi-Run Trend Analysis**: Computes pass-rate trajectory, linear slope, flapping test sets, and slowest duration-drift outliers across sequential CI runs.
  **多轮趋势评估**：计算通过率走势、趋势斜率、状态翻转用例与耗时恶化排行。
- **Release Gate Verdict**: Evaluates configurable gates (`max_new_failures`, `min_pass_rate`, `max_duration_regression_pct`) and emits `pass`/`warn`/`block`.
  **发布门禁判定**：按新增失败数、最低通过率与耗时回退阈值输出门禁结论。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_runs` | Compare baseline vs candidate JUnit XML / pytest JSON / normalized run dicts. |
| `compute_trend` | Compute pass-rate trajectory, flapping tests, and duration drift across 2+ runs. |
| `find_duration_regressions` | List tests exceeding duration growth thresholds between two runs. |
| `evaluate_release_gate` | Decide `pass`/`warn`/`block` against new-failure and pass-rate gates. |
| `parse_run` | Normalize a JUnit XML string or pytest JSON string into structured cases. |

## CLI Usage / 命令行用法

```bash
python -m src.junit_trend_diff --list-tools
python -m src.junit_trend_diff --tool parse_run --args '{"content": "<testsuite><testcase name=\"t1\" time=\"0.1\"/></testsuite>"}'
```

## Python API Example / Python 调用示例

```python
from src.junit_trend_diff import handle_tool

out = handle_tool("diff_runs", {"baseline": "<testsuite><testcase name='a' time='0.1'/></testsuite>", "candidate": "<testsuite><testcase name='a' time='0.2'><failure/></testcase></testsuite>"})
print(out["ok"], out["result"]["newly_broken"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
