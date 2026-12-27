# git-author-stats — Bus-Factor, Timezone & Review-Pair Graph / 仓库贡献者时区协作图与评审配对统计

Pure Python 3.12 stdlib MCP plugin that analyzes contributor commit and review history JSON to compute module bus-factor risk, UTC timezone collaboration overlap windows, reviewer pairing strength, and mentoring suggestions.

纯 Python 3.12 标准库实现的 MCP 插件，通过分析提交与评审历史计算模块巴士因子风险、贡献者 UTC 时区重叠协作窗口、评审配对关系网及结对带教建议。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compute_bus_factor` | Compute per-module author ownership share and bus-factor risk | 计算各模块贡献者占比与巴士因子单点风险 |
| `analyze_timezone_overlap` | Estimate UTC working-hour overlap windows across contributors | 计算贡献者之间的 UTC 工作时段重叠窗口 |
| `build_review_pair_graph` | Build author-to-reviewer collaboration edges and spot siloed pairs | 构建作者-评审人协作图并识别孤立小圈子 |
| `render_collab_report` | Render a Markdown report covering bus factor, timezones, and review pairs | 生成包含巴士因子、时区窗口与评审配对的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_author_stats --list-tools
python -m src.git_author_stats --tool compute_bus_factor --args '{"commits":[{"author":"alice","module":"core","tz_offset":8}]}'
```
