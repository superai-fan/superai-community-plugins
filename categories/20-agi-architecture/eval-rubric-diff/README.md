# Eval Rubric Version Diff & Weight Parity (`superai-eval-rubric-diff`)

**English** | Pure Python 3.12 stdlib MCP plugin that validates and diffs LLM-as-a-judge grading rubrics, tracking criterion additions/removals, weight drift and normalization errors, scale changes, anchor-text edits, and simulated score shifts.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于校验与对比两版 LLM 裁判评分量表，追踪维度增删、权重漂移与归一化偏差、分值范围变化、评分锚点修改以及对历史得分的模拟影响。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_rubric` | Validate rubric criteria, positive weights, sum=1, and anchors / 校验量表维度、权重和为 1 与评分锚点完备性 |
| `diff_rubrics` | Diff v1 vs v2 rubrics reporting criterion, weight & scale shifts / 对比两版量表的维度、权重与量纲变动 |
| `simulate_score_shift` | Replay sample dimension scores to quantify v1->v2 total drift / 用样本维度分模拟量表改版带来的总分偏移 |
| `render_rubric_changelog` | Render a concise Markdown rubric evolution changelog / 生成量表版本变更说明 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_rubric_diff --list-tools
python -m src.eval_rubric_diff --tool validate_rubric --args '{"rubric":{"criteria":[{"id":"accuracy","weight":0.6,"max_score":5},{"id":"clarity","weight":0.4,"max_score":5}]}}'
```
