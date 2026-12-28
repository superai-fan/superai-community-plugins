# Golden Reference Version Diff & Drift QA (`superai-eval-golden-diff`)

**English** | Pure Python 3.12 stdlib MCP plugin that diffs two versions of a golden QA/benchmark dataset, tracking added/removed/relabeled/modified cases, label-distribution drift (TVD/JS), and cross-version score comparability.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于对比新旧两版评测金标准集，追踪新增、删除、改标与题面变更样本，量化标签分布漂移并给出跨版本基线可比性结论。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `diff_golden_sets` | Track added, removed, relabeled, and prompt-edited cases / 追踪新增、删除、改标与题面编辑样本 |
| `measure_label_drift` | Compute total-variation distance of label distributions / 计算标签分布漂移的总变差距离（TVD） |
| `score_comparability` | Rate whether v1/v2 benchmark scores remain comparable / 评估新旧基准成绩是否仍具直接可比性 |
| `render_changelog_md` | Render a concise Markdown dataset changelog table / 生成数据集版本变更日志 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_golden_diff --list-tools
python -m src.eval_golden_diff --tool diff_golden_sets --args '{"dataset_v1":[{"id":"q1","input":"hi","expected":"ok"}],"dataset_v2":[{"id":"q1","input":"hi","expected":"pass"}]}'
```
