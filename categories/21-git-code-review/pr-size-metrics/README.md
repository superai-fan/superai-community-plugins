# PR Reviewability, Cognitive Load & Churn (`pr-size-metrics`)

PR 可评审度认知负荷与代码震荡评分 — Pure Python stdlib MCP plugin analyzing unified diffs to quantify hunk scatter, indentation/nesting delta, file count, churn ratio, cognitive load index, and estimated reviewer minutes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_pr_metrics` | Parse unified diff text to extract file count, hunk count, churn ratio, and nesting delta. | 解析统一 diff 提取文件数、hunk 数、震荡比率与嵌套增量。 |
| `score_reviewability` | Calculate 0–100 reviewability score, grade (A–F), and cognitive load estimate. | 计算 0–100 可评审度评分、等级（A–F）与认知负荷估算。 |
| `estimate_reviewer_minutes` | Estimate reviewer time factoring file switching overhead and hunk density. | 结合文件切换开销与 hunk 密度估算评审所需分钟数。 |
| `render_reviewability_report` | Output a concise Markdown reviewability scorecard with splitting tips. | 输出含拆分建议的 Markdown 可评审度评分报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_size_metrics --list-tools
python -m src.pr_size_metrics --tool score_reviewability --args '{"diff_text":"diff --git a/app.py b/app.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `math`, `re`, `typing`).
- Pure text analysis; zero git subprocess, filesystem, or network access.
