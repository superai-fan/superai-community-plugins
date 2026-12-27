# Coverage Delta & Diff Gate Advisor / 测试覆盖率差分与门禁顾问

Pure-Python 3.12 stdlib offline `coverage.json` and LCOV analyzer, baseline-vs-PR delta calculator, patch-coverage gate, and high-impact test target ranker.
纯 Python 3.12 标准库离线 `coverage.json` / LCOV 分析、基线差分、增量覆盖率门禁与高价值补测文件排名插件。

- Homepage: <https://superai.fan/plugins/cov-delta-advisor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Dual-Format Parser**: Parses `coverage.py` JSON (`coverage.json`) and standard LCOV (`SF:`/`DA:`/`BRDA:`/`end_of_record`) reports with auto-detection.
  **双格式解析**：自动识别并解析 `coverage.json` 与 LCOV 覆盖率报告。
- **Baseline vs PR Delta**: Computes overall and per-file line/branch deltas, detects newly added files, regressions, and newly uncovered line numbers.
  **基线与 PR 差分**：量化整体及单文件覆盖率变化，定位回退与新增未覆盖行。
- **Patch-Coverage Gate**: Checks changed line ranges against configurable patch-coverage and regression thresholds.
  **增量覆盖率门禁**：按变更行集合校验补测率与最大允许回退幅度。
- **Priority Test Ranking**: Ranks uncovered files by missed statement volume, branch gaps, and relative deficit to maximize test ROI.
  **补测优先级排名**：按未覆盖语句与分支数综合排序，定位最具收益的补测目标。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_coverage` | Parse `coverage.json` or LCOV text into normalized line/branch records. |
| `compare_coverage` | Compute baseline vs candidate coverage deltas and newly uncovered lines. |
| `check_patch_gate` | Enforce patch-coverage threshold on changed lines and regression limits. |
| `rank_test_targets` | Rank files with the highest missed-line / branch-gap impact for testing. |
| `summarize_hotspots` | Collapse missing line numbers into readable line ranges per low-coverage file. |

## CLI Usage / 命令行用法

```bash
python -m src.cov_delta_advisor --list-tools
python -m src.cov_delta_advisor --tool parse_coverage --args '{"content": "SF:app/main.py\nDA:1,1\nDA:2,0\nend_of_record\n"}'
```

## Python API Example / Python 调用示例

```python
from src.cov_delta_advisor import handle_tool

out = handle_tool("parse_coverage", {"content": "SF:app/main.py\nDA:1,1\nDA:2,0\nend_of_record\n"})
print(out["ok"], out["result"]["summary"]["line_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
