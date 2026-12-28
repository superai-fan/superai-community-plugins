# pr-file-hotspot — High-Churn & High-Bug Risk File Radar / 高频震荡与缺陷密集文件风险雷达

Pure Python 3.12 stdlib MCP plugin that combines commit frequency, bugfix-commit ratio, line churn, and author count to rank risky files needing deeper code review or refactoring.

纯 Python 3.12 标准库实现的 MCP 插件，综合提交频次、缺陷修复比例、改动行数与作者分散度评估文件风险分，识别高频震荡且缺陷密集的热点文件。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `rank_file_hotspots` | Compute 0–100 composite hotspot scores per file from commit records | 基于提交记录计算每个文件的 0–100 复合风险热点分 |
| `score_pr_touch_risk` | Evaluate a PR's changed files against the repository hotspot radar | 对照仓库热点雷达评估当前 PR 的触碰风险 |
| `summarize_directory_risk` | Roll up file-level hotspot scores by directory prefix | 按目录聚合文件级风险分以定位脆弱子系统 |
| `render_hotspot_radar` | Generate a Markdown hotspot radar report with action recommendations | 生成包含热点排行榜与评审建议的 Markdown 雷达报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_file_hotspot --list-tools
python -m src.pr_file_hotspot --tool rank_file_hotspots --args '{"commits":[{"title":"fix: retry","author":"alice","files":[{"path":"src/net.py","churn":40}]}]}'
```
