# Oversized PR Slicer & Stack Planner (`pr-size-splitter`)

超大 PR 拆分与堆叠评审规划器 — Pure Python stdlib MCP plugin for parsing unified diffs, profiling PR review size/risk, clustering related files by directory and dependencies, and planning ordered stacked PR slices.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_unified_diff` | Parse unified diff text into file-level stats, hunks, added/removed line counts, and change kinds. | 解析统一 diff 文本，提取文件级增删统计、hunk 区间与变更类型。 |
| `score_pr_risk` | Grade PR size (XS–XXL), detect test/docs/config balance, and flag high-risk paths or churn hotspots. | 评估 PR 体积等级（XS–XXL），检查测试/文档配套情况并标记高风险路径。 |
| `plan_stacked_prs` | Partition oversized diffs into ordered, dependency-aware stacked PR slices within a target line budget. | 基于目标行数预算与依赖顺序将超大 PR 拆分为可评审的堆叠子 PR 方案。 |
| `render_stack_markdown` | Render a stacked PR plan as a reviewer-friendly Markdown checklist with slice dependency links. | 将堆叠 PR 方案渲染为面向评审人的 Markdown 拆分清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_size_splitter --list-tools
python -m src.pr_size_splitter --tool parse_unified_diff --args '{"diff_text":"diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure text analysis; zero git subprocess calls, zero filesystem or network access.
