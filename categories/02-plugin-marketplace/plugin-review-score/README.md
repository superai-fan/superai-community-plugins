# Plugin Review Scorecard / 插件上架评审评分卡

Pure-Python 3.12 stdlib marketplace submission scorecard evaluating manifest quality, bilingual docs, tool specs, safety signals, and test metrics.
纯 Python 3.12 标准库离线插件上架评审评分卡插件，覆盖清单质量、双语文档、工具契约、安全信号与测试指标综合裁决。

- Homepage: <https://superai.fan/plugins/plugin-review-score>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Weighted Multi-Axis Rubric**: Score manifest (25%), docs/spec (25%), safety (30%), and tests/LOC (20%) independently on a 0–100 scale.
  **多维加权评审**：从清单、文档契约、安全审计与测试质量四个维度独立打分。
- **Approval Gate Decisions**: Emit `approve`, `revise`, or `hold` verdicts with explicit blockers and prioritized revision notes.
  **上架门禁裁决**：输出 `approve`/`revise`/`hold` 决策、阻塞项与整改清单。
- **Batch Submission Triage**: Rank multiple plugin submissions by readiness score and summarize approval pipeline counts.
  **批量评审分流**：按得分排序候选插件并汇总各状态数量。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_manifest_quality` | Score manifest completeness, bilingual summaries, and intent tags (0–100). |
| `score_docs_and_spec` | Score README/LICENSE signals, bilingual coverage, and TOOL_SPEC hygiene (0–100). |
| `score_safety_and_tests` | Score security audit signals, test pass rate, count, and effective LOC (0–100). |
| `evaluate_submission` | Compute weighted overall score, grade, blockers, and approve/revise/hold verdict. |
| `batch_triage_submissions` | Triage and rank multiple plugin submissions in one pass. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_review_score --list-tools
python -m src.plugin_review_score --tool score_safety_and_tests --args '{"red_findings": 0, "yellow_findings": 1, "tests_passed": 8, "tests_total": 8, "effective_loc": 320}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_review_score import handle_tool

out = handle_tool("score_safety_and_tests", {"red_findings": 0, "tests_passed": 10, "tests_total": 10, "effective_loc": 350})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
