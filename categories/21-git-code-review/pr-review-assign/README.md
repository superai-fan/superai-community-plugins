# pr-review-assign — Workload & Expertise Reviewer Assigner / 负载与专长感知 PR 评审自动指派器

Pure Python 3.12 stdlib MCP plugin that selects PR reviewers by balancing path/domain expertise, current pending review queue load, out-of-office (OOO) status, capacity caps, and optional shadow-reviewer pairing.

纯 Python 3.12 标准库实现的 MCP 插件，综合领域/路径专长、当前待审队列负载、休假状态（OOO）与容量上限自动分配 PR 评审人，并可附加见习评审人以降低巴士因子风险。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `assign_reviewers` | Assign N reviewers for a single PR with transparent scoring breakdown | 为单个 PR 选择最优评审人并输出透明打分依据 |
| `assign_pr_batch` | Route a queue of PRs sequentially while updating live reviewer load counters | 批量按顺序分配多个 PR 并动态更新评审负载 |
| `check_reviewer_capacity` | Report available vs saturated vs OOO reviewers across a team | 汇报团队评审人可用容量、饱和与休假状态 |
| `render_assignment_plan` | Render a Markdown reviewer assignment summary with rationale and load table | 生成包含指派结果与最终负载表的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_review_assign --list-tools
python -m src.pr_review_assign --tool assign_reviewers --args '{"pr":{"id":5,"author":"dev1","paths":["src/auth/jwt.py"]},"reviewers":[{"name":"alice","domains":["auth"],"open_reviews":1,"max_reviews":5}]}'
```
