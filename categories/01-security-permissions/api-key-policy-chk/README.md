# API Key Lifecycle & Rotation Auditor / API 密钥生命周期与轮换审计器

Pure-Python 3.12 stdlib offline API-key lifecycle, naming, expiry, and rotation policy auditor.
纯 Python 3.12 标准库离线 API 密钥生命周期、命名规范、有效期与轮换排期审计插件。

- Homepage: <https://superai.fan/plugins/api-key-policy-chk>
- License: MIT

## Features / 核心功能

- **Metadata-Only Inventory Audit**: Audits key metadata (prefix, owner, scopes, created/expires/last_used timestamps) without ever requiring raw secret values.
  **零明文元数据审计**：仅分析前缀、归属人、权限范围、创建/过期/最近使用时间等元数据，绝不要求真实密钥明文。
- **Expiry, Age & Staleness Checks**: Flags missing expiration, expired active keys, excessive lifetimes, overdue rotation windows, and stale unused keys.
  **过期、超龄与闲置检测**：识别永不过期、已过期仍启用、超长存活与长期闲置密钥。
- **Prefix & Environment Conventions**: Verifies structured key prefixes (`<service>_<env>_`) and flags prod/staging confusion or inconsistent naming.
  **前缀与环境规范**：校验结构化前缀约定并防止生产/测试环境混用。
- **Rotation Schedule & Inventory Diff**: Prioritizes P0/P1/P2 rotation plans and tracks newly added, revoked, expired, and scope-expanded keys across snapshots.
  **轮换排期与快照对比**：输出分级轮换计划并对比两次资产快照变化。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_key_inventory` | Audit API-key metadata records for age, expiry, owner, scopes, and staleness. |
| `check_key_naming` | Validate key prefix naming and environment segregation conventions. |
| `plan_rotation_schedule` | Generate a prioritized P0/P1/P2 key rotation schedule. |
| `evaluate_key_policy` | Score a key-management policy object against recommended lifecycle caps. |
| `diff_key_inventories` | Compare before/after inventory snapshots for added, removed, or widened keys. |

## CLI Usage / 命令行用法

```bash
python -m src.api_key_policy_chk --list-tools
python -m src.api_key_policy_chk --tool check_key_naming --args '{"prefixes": ["pay_prod_", "bad"]}'
```

## Python API Example / Python 调用示例

```python
from src.api_key_policy_chk import handle_tool

out = handle_tool("evaluate_key_policy", {
    "policy": {"max_ttl_days": 90, "rotation_days": 90, "stale_revoke_days": 30, "require_owner": True, "require_scoped": True}
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
