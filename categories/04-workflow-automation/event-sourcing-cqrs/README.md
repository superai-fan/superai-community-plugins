# CQRS & Projection Validator / CQRS 读写分离与投影校验器

Pure-Python 3.12 stdlib CQRS command, event, and read-model projection validator with deterministic rebuild checks and read-lag simulation.
纯 Python 3.12 标准库 CQRS 命令、事件与读模型投影校验器，支持确定性重建一致性检验与读延迟边界模拟。

- Homepage: <https://superai.fan/plugins/event-sourcing-cqrs>
- License: MIT

## Features / 核心功能

- **CQRS Spec Validation**: Verifies command idempotency flags, continuous event versioning, and projection subscription links.
  **CQRS 契约校验**：检验命令幂等键声明、事件版本连续性与投影订阅完整性。
- **Deterministic Projection Rebuild**: Replays ordered events into read models and checks SHA-256 checksum parity against incremental states.
  **确定性投影重建**：重放事件流并与增量读模型比对 SHA-256 校验和。
- **Command Idempotency Check**: Flags duplicate command IDs and payload conflicts across command batches.
  **命令幂等性核查**：检测重复命令 ID 与同键异参冲突。
- **Read-Lag Simulation & Architecture Audit**: Estimates p50/p95 write-to-read lag and scores overall CQRS readiness.
  **读延迟评估与架构体检**：测算最终一致性延迟并输出架构评分。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_cqrs_spec` | Validate commands, events, versions, and projection subscriptions. |
| `simulate_projection_rebuild` | Rebuild a read-model projection and verify checksum parity. |
| `check_command_idempotency` | Detect duplicate command IDs and payload mismatches. |
| `estimate_read_lag` | Estimate p50/p95 eventual-consistency lag under burst writes. |
| `audit_cqrs_architecture` | Score CQRS safety, versioning, rebuildability, and lag controls. |

## CLI Usage / 命令行用法

```bash
python -m src.event_sourcing_cqrs --list-tools
python -m src.event_sourcing_cqrs --tool simulate_projection_rebuild --args '{"events": [{"type": "order_created", "id": "o1", "op": "upsert", "data": {"total": 10}}]}'
```

## Python API Example / Python 调用示例

```python
from src.event_sourcing_cqrs import handle_tool

events = [
    {"type": "item_added", "id": "c1", "op": "sum", "field": "qty", "value": 2},
    {"type": "item_added", "id": "c1", "op": "sum", "field": "qty", "value": 3},
]
out = handle_tool("simulate_projection_rebuild", {"events": events})
print(out["ok"], out["result"]["read_model"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
