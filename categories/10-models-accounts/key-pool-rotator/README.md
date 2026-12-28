# Key Pool Rotator / 凭据槽位轮换与隔离管理器

**ID:** `superai-key-pool-rotator`  
**Category:** 模型与账号接入  
**Execution Mode:** `hybrid`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Key Pool Rotator orchestrates API credential pools using strictly opaque slot IDs and masked hints — it never accepts, stores, or logs real secrets. It provides round-robin, LRU, and health-weighted rotation, cooldown quarantine after rate limits or errors, quota-exhaustion failover, and structured rotation audit logs.

凭据槽位轮换与隔离管理器仅接受不透明槽位 ID 与掩码提示，绝不存储或记录真实密钥。支持轮询、LRU 与健康度轮换策略、限流/异常冷却隔离、配额耗尽自动转移与结构化审计日志。

## Features / 核心特性

- **Opaque slot safety / 安全槽位隔离**: Validates slot identifiers and masked hints so raw credentials are rejected by design.
- **Rotation strategies / 轮换策略**: Supports `round_robin`, `lru` (least recently used), and `health` selection.
- **Cooldown & exhaustion / 冷却与耗尽隔离**: Automatically quarantines slots on `rate_limited`, `transient_error`, `auth_error`, or `quota_exhausted` events with configurable recovery windows.
- **Audit trail / 轮换审计日志**: Appends bounded, timestamped transition events for full observability.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `select_slot` | Choose the next available opaque slot using `round_robin`, `lru`, or `health` strategy. |
| `record_slot_event` | Record a slot outcome (`success`, `rate_limited`, `quota_exhausted`, `auth_error`, `transient_error`) and update audit log. |
| `pool_status` | Summarize slot states, availability counts, health scores, and recent audit events. |

## CLI Usage / 命令行用法

```text
python src/key_pool_rotator.py --list-tools
python src/key_pool_rotator.py --tool select_slot --args '{"slots":[{"slot_id":"slot-alpha","hint":"****a1b2"},{"slot_id":"slot-beta","hint":"****c3d4"}],"strategy":"round_robin"}'
```

## Python API Example / Python 调用示例

```python
from src.key_pool_rotator import handle_tool

pick = handle_tool(
    "select_slot",
    {
        "slots": [
            {"slot_id": "slot-alpha", "hint": "****a1b2"},
            {"slot_id": "slot-beta", "hint": "****c3d4"},
        ],
        "strategy": "lru",
        "now_ts": 100.0,
    },
)
assert pick["ok"] is True and pick["result"]["selected_slot"] == "slot-alpha"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
