# Role Access Review Planner / 权限定期复核与认证规划器

Offline SOC2/ISO27001 periodic access-recertification campaign planner written in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 SOC2/ISO27001 定期权限复核与认证规划工具，零网络调用。

## Features / 核心特性

- **Risky grant flagging / 风险授权识别**: Flags privileged roles, stale/unused grants, orphaned accounts, missing justifications, and separation-of-duties conflicts.
- **Independent reviewer assignment / 独立复核人分配**: Assigns reviewers preventing self-review while balancing workload across managers and app owners.
- **Attestation SLA tracking / 认证 SLA 追踪**: Identifies overdue and due-soon attestation items with escalation lists.
- **Completion dashboard / 完成度仪表盘**: Aggregates approval/revocation rates, risk coverage, and progress per reviewer and application.
- **Markdown audit export / 审计报告导出**: Generates clean compliance-ready Markdown recertification summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `flag_risky_grants` | Classify stale, privileged, orphaned, and undocumented access grants. | 识别闲置、特权、孤儿及缺少理由的授权记录。 |
| `assign_reviewers` | Assign independent reviewers avoiding self-attestation and overload. | 分配独立复核人，避免自审与任务过载。 |
| `track_campaign_sla` | Track overdue, due-soon, and completed attestation items against a due day. | 按截止日期跟踪逾期、临期及已完成复核项。 |
| `compute_completion_dashboard` | Summarize completion %, revoke rate, and per-app/reviewer metrics. | 汇总完成率、回收率及按应用/复核人统计。 |
| `render_review_markdown` | Export a compliance-ready Markdown access-review campaign summary. | 导出面向合规审计的 Markdown 复核汇总报告。 |

## CLI Usage / 命令行用法

```text
python src/role_access_review.py --list-tools
python src/role_access_review.py --tool flag_risky_grants --args '{"grants":[{"grant_id":"G1","user":"alice","app":"prod-db","role":"admin","last_used_days":120}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "flag_risky_grants",
    {"grants": [{"grant_id": "G1", "user": "alice", "app": "prod-db", "role": "admin", "last_used_days": 120}]},
)
print(result["ok"], result["result"]["high_risk_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
