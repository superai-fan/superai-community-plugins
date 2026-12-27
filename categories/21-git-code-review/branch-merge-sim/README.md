# Release Train & Branch Merge Topology Planner (`branch-merge-sim`)

发版列车与多分支合入拓扑规划器 — Pure Python stdlib MCP plugin simulating multi-branch merge ordering into release trains, measuring branch staleness/drift, estimating cherry-pick lag, and recommending low-conflict integration waves.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_branch_drift` | Evaluate commits-behind, age, and touched-file overlap risk for active feature branches. | 评估活跃分支落后提交数、存活天数与文件重叠漂移风险。 |
| `simulate_release_train` | Order candidate branches into a release train honoring dependencies and minimizing conflict cost. | 兼顾依赖顺序与最小冲突成本，规划发版列车合入序列。 |
| `estimate_cherry_pick_lag` | Identify commits missing from a target release branch and measure backport/cherry-pick lag. | 识别目标发版分支缺失的提交并估算回移/cherry-pick 滞后。 |
| `render_train_plan` | Render a Markdown release-train boarding plan with Mermaid merge topology. | 生成带 Mermaid 拓扑图的 Markdown 发版列车登车计划。 |

## CLI Usage / 命令行用法

```bash
python -m src.branch_merge_sim --list-tools
python -m src.branch_merge_sim --tool simulate_release_train --args '{"branches":[{"name":"feat/a","files":["ui.py"],"behind":2},{"name":"feat/b","files":["api.py"],"behind":1}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `typing`).
- Pure scheduling and simulation over caller-provided branch metadata; zero git subprocess or network access.
