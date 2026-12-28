# Repo Velocity, Review-Turn & Author Stats (`git-commit-stats`)

仓库提交速率评审轮次与活跃度统计器 — Pure Python stdlib MCP plugin computing weekly delivery velocity, weekday/hour commit distributions, after-hours load ratio, PR size trends, review-turn stats, and maintainer share concentration from commit/PR JSON logs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_commit_velocity` | Aggregate commit timestamps into ISO-week buckets, weekday/hour histograms, and after-hours share. | 按 ISO 周、工作日与小时统计提交速率及非工作时间占比。 |
| `analyze_author_concentration` | Compute author commit shares, active counts, and top-1/top-3 concentration ratios. | 计算作者提交占比、活跃人数与 Top-1/Top-3 集中度。 |
| `summarize_pr_trends` | Compute average/p90 PR size, review turns, and size-trend direction over ordered PRs. | 统计 PR 规模均值/p90、平均评审轮次与体量变化趋势。 |
| `render_velocity_report` | Render a Markdown repository velocity and maintainer health summary. | 生成简洁的 Markdown 仓库速率与维护者健康度报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_commit_stats --list-tools
python -m src.git_commit_stats --tool compute_commit_velocity --args '{"commits":[{"author":"alice","timestamp":"2026-12-01T10:00:00Z"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `datetime`, `json`, `math`, `typing`).
- Pure analytics over caller-supplied JSON metadata; zero git subprocess or network access.
