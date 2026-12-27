# GDPR/CCPA DSR SLA Workflow Tracker / GDPR/CCPA 数据主体请求 SLA 追踪器

Offline workflow tracker for GDPR and CCPA Data Subject Requests (`access`, `erasure`, `portability`, `rectification`, `opt_out`). Calculates statutory deadlines and extensions, verifies downstream system deletion receipts, and emits a compliance scorecard. Pure Python 3.12 stdlib, zero network calls.

用于 GDPR 与 CCPA 数据主体请求（访问、删除、可携、更正、退订）的离线 SLA 工作流追踪器：计算法定期限与延期窗口、核验下游系统删除回执并生成合规评分卡。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Statutory Deadline Calculation**: Track GDPR (30 days + 60-day extension) and CCPA (45 days + 45-day extension) clocks with due-soon and breach alerts.
- **Extension Validation**: Verify whether complex-request extensions are properly notified and within legal maximum caps.
- **System Deletion Receipt Verification**: Reconcile expected downstream data stores against submitted erasure receipts to detect incomplete purges.
- **Compliance Scorecard**: Compute on-time closure rate, average fulfillment days, overdue backlog, and receipt completeness score.
- **Audit Digest Builder**: Produce deterministic summary report without storing raw personal data (opaque request IDs only).

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_dsr_slas` | Compute statutory deadlines, extensions, and breaches / 计算 DSR 法定期限与逾期状态 |
| `verify_deletion_receipts` | Reconcile expected systems vs. deletion receipts / 核验下游系统删除回执完整性 |
| `validate_extension` | Validate GDPR/CCPA extension legality and notice / 校验延期合法性与通知义务 |
| `compute_compliance_scorecard` | Compute SLA on-time rate and erasure hygiene score / 计算合规评分卡 |
| `generate_dsr_queue_plan` | Prioritize open DSRs by deadline urgency and risk / 按紧急程度生成待办处理队列 |

## CLI Usage / 命令行用法

```bash
python -m src.gdpr_dsr_tracker --list-tools
python -m src.gdpr_dsr_tracker --tool evaluate_dsr_slas --args '{"as_of":"2026-02-15","requests":[{"id":"DSR-1","regime":"gdpr","type":"erasure","received_at":"2026-01-01","status":"open"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "verify_deletion_receipts",
    {
        "expected_systems": ["core-db", "analytics", "backups"],
        "receipts": [
            {"system": "core-db", "status": "deleted", "completed_at": "2026-01-10"},
            {"system": "analytics", "status": "deleted", "completed_at": "2026-01-12"},
        ],
    },
)
print(res["ok"], res["result"]["missing_systems"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
