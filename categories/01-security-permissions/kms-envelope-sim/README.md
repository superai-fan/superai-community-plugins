# KMS Envelope Encryption & Rotation Simulator / KMS 信封加密与轮换模拟器

Pure metadata simulator for KMS envelope encryption and DEK/KEK rotation governance. Models data-key caching, KMS call savings, KEK re-wrap blast radius, lifecycle state transitions, and cryptographic algorithm policy checks. Zero real keys, zero network calls.

纯元数据 KMS 信封加密与 DEK/KEK 轮换治理模拟器：建模数据密钥缓存命中与调用节省、KEK 重封装爆炸半径、密钥生命周期状态转换及算法合规校验。不处理真实密钥，零网络调用。

## Features / 核心功能

- **DEK Cache Simulation**: Estimate KMS `GenerateDataKey` calls, cache hit ratio, cost savings, and exposure window under TTL and max-message caps.
- **Re-Wrap Blast Radius**: Model total records, batch throughput, duration, and rollback checkpoints when rotating a Key Encryption Key (KEK).
- **Lifecycle State Machine**: Validate safe KMS key state transitions (`pending_import` → `enabled` → `disabled` → `pending_deletion` → `destroyed`).
- **Algorithm & Policy Audit**: Check key metadata for approved AEAD ciphers, rotation intervals, multi-region replication, and deletion wait periods.
- **Rotation Cadence Planner**: Recommend rotation intervals balancing re-wrap cost against compromise-exposure limits.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `simulate_dek_cache` | Model DEK cache TTL/max-use calls and savings / 建模 DEK 缓存调用次数与节省比例 |
| `estimate_rewrap_blast_radius` | Compute KEK re-wrap workload, ETA, and batches / 估算 KEK 重封装任务规模与耗时 |
| `validate_key_transition` | Validate KMS key lifecycle state transition / 校验 KMS 密钥状态转换合规性 |
| `audit_kms_key_policy` | Audit key metadata algorithm and rotation policy / 审计密钥算法、轮换周期与保护策略 |
| `plan_rotation_cadence` | Recommend KEK/DEK rotation intervals under SLAs / 规划满足 SLA 的密钥轮换周期 |

## CLI Usage / 命令行用法

```bash
python -m src.kms_envelope_sim --list-tools
python -m src.kms_envelope_sim --tool simulate_dek_cache --args '{"encrypt_rps":200,"cache_ttl_sec":300,"max_messages_per_dek":1000}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "validate_key_transition",
    {"current_state": "enabled", "target_state": "pending_deletion", "pending_deletion_days": 30},
)
print(res["ok"], res["result"]["allowed"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
