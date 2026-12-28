# Memory Audit Trail / 记忆变更防篡改审计账本

Pure-Python 3.12 stdlib append-only memory mutation ledger with SHA-256 hash chaining.
纯 Python 3.12 标准库离线追加式记忆变更审计账本与哈希链校验插件。

- Homepage: <https://superai.fan/plugins/memory-audit-trail>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tamper-Evident Hash Chain**: Appends `insert`, `update`, `delete`, `pin`, and `unpin` events linked via SHA-256 digests so any silent alteration breaks verification.
  **防篡改哈希链**：为每次变更事件记录操作者、原因并链接 SHA-256 摘要。
- **Chain Integrity Verification**: Recomputes every link digest and pinpoints the exact first corrupted, missing, or reordered sequence number.
  **链路完整性校验**：逐条重算哈希并精确定位首个被篡改或乱序的序号。
- **Point-in-Time Reconstruction**: Replays events up to any sequence number or ISO timestamp to rebuild the exact memory state.
  **时间点状态重建**：按序号或时间戳重放事件流以还原任意时刻的记忆快照。
- **Churn Burst Detection**: Identifies actors or keys exhibiting abnormally high mutation bursts within a sliding window.
  **异常抖动突发检测**：识别短时间窗口内变更过频的键或操作者。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `append_events` | Build or extend a SHA-256 hash-chained ledger from mutation events. |
| `verify_chain` | Verify hash-chain integrity and report exact sequence tampering mismatches. |
| `reconstruct_state` | Replay events up to a target sequence or timestamp to rebuild memory state. |
| `detect_churn` | Flag keys or actors with abnormal mutation burst counts within a time window. |
| `summarize_ledger` | Summarize event counts by action, actor, pin counts, and head digest. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_audit_trail --list-tools
python -m src.memory_audit_trail --tool append_events --args '{"events": [{"action": "insert", "key": "k1", "value": "v1", "actor": "bot", "reason": "init", "timestamp": "2026-12-01T00:00:00Z"}]}'
```

## Python API Example / Python 调用示例

```python
from src.memory_audit_trail import handle_tool

events = [{"action": "insert", "key": "tz", "value": "UTC", "actor": "alice", "reason": "setup", "timestamp": "2026-12-01T00:00:00Z"}]
ledger = handle_tool("append_events", {"events": events})["result"]
check = handle_tool("verify_chain", {"ledger": ledger["ledger"]})
print(check["ok"], check["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
