# pr-stale-triage — Open PR Aging, Conflict & Stale Triage / 积压 PR 老化冲突与催审分流看板

Pure Python 3.12 stdlib MCP plugin for scoring open pull request aging, merge conflicts, review stalls, and stale backlogs with deterministic action routing and Markdown triage reports.

纯 Python 3.12 标准库实现的 MCP 插件，用于量化评估开放 PR 的老化程度、合并冲突、评审停滞与积压风险，自动输出催审/变基/关闭分流队列及 Markdown 看板报告。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `score_pr_backlog` | Score each open PR by age, idle stall, conflict, CI failure, size, and priority labels | 按老化天数、停滞时长、冲突、CI 失败、体量与优先级标签计算风险分 |
| `route_pr_actions` | Classify PRs into `ping_reviewer`, `rebase_author`, `fix_ci`, `ready_to_merge`, `stale_warning`, `close_candidate`, or `active` | 将 PR 分流至催审、变基、修 CI、可合并、过期预警、关闭候选等动作队列 |
| `summarize_reviewer_load` | Aggregate pending PR counts, average wait days, and overdue items per reviewer/team | 按评审人统计待审积压数、平均等待天数与超时 PR |
| `render_triage_board` | Generate a structured Markdown triage board with priority queues and nudges | 生成包含分流队列与催审建议的 Markdown 治理看板 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_stale_triage --list-tools
python -m src.pr_stale_triage --tool route_pr_actions --args '{"prs":[{"id":12,"title":"feat: cache","author":"alice","created_days_ago":25,"last_activity_days_ago":12,"review_status":"pending","ci_status":"passing","has_conflict":false,"labels":["P1"]}]}'
```
