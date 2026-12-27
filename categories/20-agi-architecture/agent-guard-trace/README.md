# Policy Audit Trail & Approval Log Engine (`superai-agent-guard-trace`)

**English** | Pure Python 3.12 stdlib MCP plugin that seals SHA-256 hash-chained agent policy audit trails, verifies tamper-evident continuity, audits mandatory human-approval receipts on high-risk actions, and emits compliance summaries.

**中文** | 纯 Python 3.12 标准库 MCP 插件，使用 SHA-256 哈希链封装智能体策略审计轨迹，检验防篡改连续性、高危操作人工审批回执完整性并输出合规摘要报告。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `seal_audit_chain` | Compute sequential SHA-256 hash chain over audit events / 为审计事件序列计算防篡改 SHA-256 哈希链 |
| `verify_audit_chain` | Verify hash-chain continuity and timestamp monotonicity / 校验哈希链连续性与时间戳单调性 |
| `audit_hitl_approvals` | Check high-risk actions carry valid human-approval receipts / 核验高危操作是否附带有效人工审批回执 |
| `summarize_policy_compliance` | Summarize allow/block/escalate rates and risk breakdown / 汇总放行、拦截与人工升级比例及风险分布 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_guard_trace --list-tools
python -m src.agent_guard_trace --tool seal_audit_chain --args '{"events":[{"id":"e1","action":"read_doc","risk":"low","decision":"allow"}]}'
```
