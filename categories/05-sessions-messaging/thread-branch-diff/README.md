# Thread Branch Diff / 会话分支差异对比

Pure Python 3.12 stdlib conversation and design-branch differ. Locates shared prefixes, extracts decisions and numeric constraints from each branch, flags contradictions, and produces concise merge summaries.

纯 Python 3.12 标准库实现的对话与设计分支差异对比插件。定位公共前缀、提取决策与数值约束、检测跨分支矛盾并生成精简合并摘要。

## Features / 功能特性

- **Shared Prefix Detection / 公共前缀定位**: Finds exact or normalized fork points and calculates branch divergence ratios.
- **Position Extraction / 决策与约束提取**: Mines decisions, mandatory constraints, risks, and numeric targets (time/size/budget/percent).
- **Contradiction Detector / 矛盾冲突检测**: Flags polarity flips (allow vs forbid) and numeric target mismatches across overlapping topics.
- **Full Branch Diff / 完整分支差异**: Produces baseline, branch-only turns, constraint deltas, and convergence readiness score.
- **Merge Summary / 合并摘要输出**: Renders Markdown or JSON merge summaries ready for human sign-off.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `find_shared_prefix` | Locate common prefix and fork point between two branches / 定位双分支公共前缀与分叉点 |
| `extract_branch_positions` | Extract decisions, constraints, risks, and targets / 提取分支决策、约束与指标 |
| `detect_branch_contradictions` | Identify conflicting polarity or numeric constraints / 检测跨分支矛盾冲突 |
| `diff_thread_branches` | Compute complete diff and convergence score / 计算完整差异与收敛评分 |
| `render_branch_merge_summary` | Output Markdown or JSON merge summary / 输出 Markdown 或 JSON 合并摘要 |

## CLI Usage / 命令行用法

```bash
python -m src.thread_branch_diff --list-tools
python -m src.thread_branch_diff --tool find_shared_prefix --args '{"branch_left":[{"role":"user","text":"Design API"}],"branch_right":[{"role":"user","text":"Design API"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "detect_branch_contradictions",
    {
        "branch_left": [{"role": "eng", "text": "Decision: keep timeout at 30s and allow retries."}],
        "branch_right": [{"role": "ops", "text": "Decision: set timeout at 60s and forbid retries."}],
    },
)
print(out["result"]["contradiction_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
