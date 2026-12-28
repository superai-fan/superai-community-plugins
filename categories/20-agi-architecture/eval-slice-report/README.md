# Subgroup & Stratified Eval Breakdown Lab (`superai-eval-slice-report`)

**English** | Pure Python 3.12 stdlib MCP plugin that slices offline benchmark records by category, language, difficulty, or length bucket with Wilson 95% confidence intervals, worst-group gap detection, and Simpson's paradox reversal alerts.

**中文** | 纯 Python 3.12 标准库 MCP 插件，按类别、语言、难度或长度桶对离线评测样本做分层统计，输出 Wilson 95% 置信区间、最差子集短板、A/B 切片回归对比与辛普森悖论预警。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `slice_metrics` | Compute pass rate, Wilson CI, and gap vs overall per slice / 按维度切片计算通过率、Wilson 置信区间与整体偏差 |
| `find_worst_groups` | Rank underperforming subgroups with min-sample filtering / 过滤小样本后按短板严重度排序最差子集 |
| `compare_runs_sliced` | Diff baseline vs candidate runs per slice for hidden regressions / 分层对比基线与新版本，定位隐藏回退 |
| `detect_simpson_paradox` | Detect overall winner reversals across stratified subgroups / 检测总体胜出但在各子集中均落后的辛普森悖论 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_slice_report --list-tools
python -m src.eval_slice_report --tool slice_metrics --args '{"records":[{"passed":true,"category":"math"},{"passed":false,"category":"code"}],"slice_by":"category"}'
```
