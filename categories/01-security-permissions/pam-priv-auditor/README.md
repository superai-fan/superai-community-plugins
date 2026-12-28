# PAM Break-Glass & JIT Elevation Auditor / PAM 应急与即时提权审计器

Offline Privileged Access Management (PAM) auditor for break-glass sessions, Just-In-Time (JIT) elevations, standing-admin exposure, ticket linkage, and dual-custody approval workflows. Pure Python 3.12 stdlib, zero network calls.

面向特权访问管理（PAM）的离线审计器，覆盖应急破窗会话、即时提权（JIT）、常驻管理员暴露面、工单关联与双人复核审批流。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Standing-Admin Audit**: Flag permanent privileged principals, shared admin accounts, stale logins, and missing MFA bindings.
- **JIT Elevation Check**: Validate elevation grants for ticket references, bounded session TTL, non-self approval, and justification quality.
- **Break-Glass Review**: Enforce dual-custody approval, post-incident review deadlines, session recording, and alert firing checks.
- **Approval Hygiene Score**: Compute composite PAM posture score (0-100), risk grade, and prioritized remediation hints.
- **Off-Hours Spike Detection**: Detect repeated privileged elevations outside business hours or concentrated on a single approver.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_standing_admins` | Flag permanent or stale privileged accounts / 识别常驻或僵尸特权账号 |
| `audit_jit_elevations` | Validate JIT elevation tickets, TTLs, and approvals / 核验 JIT 提权工单、时长与审批 |
| `audit_break_glass` | Audit emergency break-glass dual-custody controls / 审计应急破窗双人复核与回溯 |
| `detect_approval_anomalies` | Spot self-approval, rubber-stamping, and off-hours bursts / 检测自批、橡皮图章与非工作时间突发 |
| `score_pam_posture` | Compute composite 0-100 PAM governance score / 计算综合 PAM 治理评分 |

## CLI Usage / 命令行用法

```bash
python -m src.pam_priv_auditor --list-tools
python -m src.pam_priv_auditor --tool audit_standing_admins --args '{"accounts":[{"id":"u1","role":"admin","standing":true,"mfa":true}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_jit_elevations",
    {
        "elevations": [
            {"id": "e1", "requester": "alice", "approver": "bob", "ticket": "INC-42", "ttl_minutes": 60}
        ],
        "max_ttl_minutes": 120,
    },
)
print(res["ok"], res["result"]["compliant"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
