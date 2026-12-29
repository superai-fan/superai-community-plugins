# Registry Audit Log / 注册表审计账本校验器

Append-only plugin registry publish/yank/transfer ledger verifier. Pure Python 3.12 standard library, zero network calls.

只追加插件注册表发布、撤回与转移审计账本校验器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Build and extend SHA-256 hash-chained append-only event ledgers (`publish`, `yank`, `unyank`, `transfer`, `deprecate`).
- Verify sequence continuity, previous-hash links, canonical entry hashes, and monotonic timestamps.
- Detect suspicious mass-yank bursts, rapid ownership jumps, and repeated post-transfer publishes.
- Replay ledger events up to any timestamp or sequence number to inspect point-in-time registry state.
- Render structured Markdown ledger integrity and anomaly reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `append_ledger_events` | Append normalized events onto a SHA-256 hash-chained ledger. | 将标准化事件追加至 SHA-256 哈希链账本。 |
| `verify_hash_chain` | Validate hash links, sequence order, and canonical digests. | 校验哈希链链接、序号连续性与规范摘要。 |
| `detect_suspicious_activity` | Alert on mass-yank bursts and rapid ownership transfers. | 检测批量撤回异常与高频所有权跳变。 |
| `replay_ledger_state` | Reconstruct plugin ownership and version state at a point in time. | 回放至指定时间或序号以还原插件归属与版本状态。 |
| `render_audit_summary` | Render a Markdown integrity, anomaly, and state summary report. | 输出 Markdown 格式的账本完整性与异常汇总报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.registry_audit_log --list-tools
python -m src.registry_audit_log --tool append_ledger_events --args '{"events": [{"event": "publish", "plugin_id": "demo", "version": "1.0.0", "actor": "alice", "timestamp": "2026-12-01T00:00:00Z"}]}'
```

## Python API / Python 调用示例

```python
from src.registry_audit_log import handle_tool

built = handle_tool(
    "append_ledger_events",
    {"events": [{"event": "publish", "plugin_id": "demo", "version": "1.0.0", "actor": "alice", "timestamp": "2026-12-01T10:00:00Z"}]},
)
verified = handle_tool("verify_hash_chain", {"ledger": built["result"]["ledger"]})
print(verified["ok"], verified["result"]["valid"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
