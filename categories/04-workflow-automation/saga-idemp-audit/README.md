# Saga Idempotency Auditor (`superai-saga-idemp-audit`)

Pure-stdlib static auditor verifying Saga step classification (compensatable, pivot, retriable), external side-effect idempotency keys, and rollback ordering.

纯标准库 Saga 步骤分类（可补偿、枢纽事务、可重试）、外部副作用幂等键与回滚顺序静态审计器。

## Features / 功能特性

- **Pivot & Step-Order Check / 枢纽事务与顺序检查**: Enforces canonical Saga ordering (`compensatable* -> pivot -> retriable*`) and catches compensatable steps placed after a pivot.
- **Side-Effect Idempotency Check / 副作用幂等检查**: Flags external mutations lacking idempotency keys, deduplication storage, or retry-safe HTTP semantics.
- **Compensation Safety Audit / 补偿动作安全审计**: Ensures every compensating handler itself is idempotent, retriable, and covers all prior compensatable steps.
- **Optimal Reordering Suggestion / 顺序重排建议**: Proposes a safer ordering separating compensatable, pivot, and retriable stages.
- **Readiness Scorecard / 就绪度评分卡**: Outputs weighted pass/warn/fail audit scores with actionable remediation notes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_step_ordering` | Validate compensatable -> pivot -> retriable order | 校验可补偿、枢纽与可重试步骤顺序 |
| `audit_side_effects` | Flag external mutations missing idempotency keys | 标记缺失幂等键的外部副作用步骤 |
| `audit_compensations` | Verify compensations are complete and idempotent | 校验补偿动作的完整性与幂等性 |
| `suggest_step_reorder` | Propose canonical risk-minimizing step ordering | 建议降低风险的标准步骤排序 |
| `score_saga_idempotency` | Full Saga idempotency audit and readiness grade | 输出 Saga 幂等综合审计评分 |

## CLI Usage / 命令行用法

```text
python -m src.saga_idemp_audit --list-tools
python -m src.saga_idemp_audit --tool check_step_ordering --args '{"steps":[{"name":"reserve","kind":"compensatable"},{"name":"charge","kind":"pivot"},{"name":"email","kind":"retriable"}]}'
```

## Python API Example / Python 调用示例

```python
from saga_idemp_audit import handle_tool

steps = [
    {"name": "reserve_stock", "kind": "compensatable", "external_effect": True, "idempotency_key": True, "compensation": {"name": "release_stock", "idempotent": True}},
    {"name": "capture_payment", "kind": "pivot", "external_effect": True, "idempotency_key": True},
    {"name": "send_receipt", "kind": "retriable", "external_effect": True, "idempotency_key": True},
]
print(handle_tool("score_saga_idempotency", {"steps": steps})["result"]["grade"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
