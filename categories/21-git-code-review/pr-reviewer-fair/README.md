# pr-reviewer-fair — Code Review Load Equity & Bus-Factor QA / 代码评审负载公平性与核心瓶颈审计器

Pure Python 3.12 stdlib MCP plugin that analyzes PR review history JSON to quantify workload Gini inequality, response-time disparity, rubber-stamp approval ratios, and bus-factor bottlenecks.

纯 Python 3.12 标准库实现的 MCP 插件，通过分析 PR 评审历史量化负载基尼系数、响应耗时差距、秒批橡皮章比例与关键人瓶颈风险，并生成轮值建议报告。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `analyze_review_equity` | Compute reviewer volume Gini index, bus-factor top share, and response-time stats | 计算评审量基尼系数、巴士因子集中度与响应耗时统计 |
| `detect_rubber_stamps` | Flag fast approvals with zero comments on non-trivial PRs per reviewer | 识别非琐碎 PR 上无评论秒批的橡皮章评审行为 |
| `suggest_review_rotation` | Recommend load rebalancing pairs between overloaded and underutilized reviewers | 给出高负载与低负载评审人之间的轮值分流建议 |
| `render_equity_report` | Generate a Markdown review fairness and bottleneck audit report | 生成包含公平性指标、瓶颈警示与轮值计划的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_reviewer_fair --list-tools
python -m src.pr_reviewer_fair --tool analyze_review_equity --args '{"reviews":[{"pr_id":1,"reviewer":"alice","response_hours":2.0,"comments":3,"approved":true,"changed_lines":120}]}'
```
