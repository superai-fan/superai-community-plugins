# Webhook mTLS Cert Planner / Webhook mTLS 证书轮换规划器

Pure-Python 3.12 stdlib planner for mTLS/webhook client-certificate expiry tracking, dual-certificate overlap validation, CA/SAN mismatch detection, and zero-downtime rollover schedules.
纯 Python 3.12 标准库 mTLS/Webhook 客户端证书到期追踪、双证重叠窗口校验、CA/SAN 链检查与零停机切换排期工具。

- Homepage: <https://superai.fan/plugins/webhook-cert-plan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Expiry Timeline Auditing**: Classifies certificates as `expired`, `critical`, `warning`, `not_yet_valid`, or `healthy` with exact remaining days.
  **到期时间线审计**：精准计算剩余天数并分级预警。
- **Dual-Cert Overlap Validation**: Ensures incoming and retiring certificates overlap by at least `min_overlap_days` with compatible SAN coverage and trusted CA lineage.
  **双证重叠窗口校验**：核验新旧证书交叠时长、SAN 覆盖与 CA 信任延续性。
- **Chain & Wildcard SAN Checks**: Detects untrusted CA IDs and mismatched exact/wildcard SAN hostnames.
  **信任链与 SAN 校验**：识别不可信签发方与域名不匹配风险。
- **Zero-Downtime Rollover Schedules**: Generates deterministic phase-by-phase Markdown rotation plans (`issue_new` -> `deploy_trust_bundle` -> `cutover_primary` -> `monitor_drain` -> `retire_old`).
  **零停机轮换排期**：自动生成五阶段平滑切换里程碑与 Markdown 手册。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_cert_expiries` | Audit certificate expiry timelines across warning and critical thresholds. |
| `validate_dual_cert_overlap` | Validate zero-downtime overlap window between old and new certificates. |
| `detect_chain_mismatches` | Detect untrusted CA issuers and SAN hostname mismatches. |
| `plan_rollover_schedule` | Generate phased zero-downtime certificate rollover milestones. |
| `render_rotation_markdown` | Render a Markdown mTLS certificate rotation schedule. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_cert_plan --list-tools
python -m src.webhook_cert_plan --tool plan_rollover_schedule --args '{"cert_id": "wh-client-1", "old_not_after": "2027-03-01T00:00:00Z", "lead_days": 30, "overlap_days": 14}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_cert_plan import handle_tool

out = handle_tool("plan_rollover_schedule", {"cert_id": "wh-client-1", "old_not_after": "2027-03-01T00:00:00Z"})
print(out["ok"], len(out["result"]["milestones"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
