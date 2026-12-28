# Plugin Rate Tier Entitlement / 插件套餐权益与门禁评估器

Pure-Python 3.12 stdlib evaluator for marketplace plan entitlements, feature gates, grandfathering exemptions, upgrade diffs, and exact `Decimal` seat math.
纯 Python 3.12 标准库离线插件套餐权益插件，支持特性门禁判定、单调性校验、豁免审计、升级对比与精确席位计费。

- Homepage: <https://superai.fan/plugins/plugin-rate-tier>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Feature Gate Evaluation**: Check tenant entitlements across `free`, `pro`, and `enterprise` tiers including grandfathered features and add-ons.
  **特性门禁评估**：结合基础套餐、历史豁免与附加包判定权益。
- **Matrix Monotonicity Check**: Confirm higher tiers strictly preserve or expand lower-tier features and numeric quotas.
  **矩阵单调性校验**：确保高档套餐不出现权益或配额倒退。
- **Exact Seat Overage & Upgrade Diff**: Compute prorated `Decimal` seat charges and highlight newly unlocked features upon upgrade.
  **席位计费与升级差异**：精确测算按天折算的席位费用并展示升级增量。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_entitlement` | Evaluate whether a tenant can access a feature or quota under its tier. |
| `validate_tier_matrix` | Verify monotonic feature/quota hierarchy across ordered tiers. |
| `compute_seat_overage` | Compute exact `Decimal` base, overage, and prorated seat costs. |
| `plan_tier_upgrade` | Diff current vs target tier showing unlocked features, quota deltas, and price diff. |
| `audit_grandfathered_tenants` | Flag expired or expiring grandfathered feature exemptions. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_rate_tier --list-tools
python -m src.plugin_rate_tier --tool evaluate_entitlement --args '{"tier": "pro", "feature": "audit_logs"}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_rate_tier import handle_tool

out = handle_tool("plan_tier_upgrade", {"current_tier": "free", "target_tier": "pro"})
print(out["ok"], out["result"]["unlocked_features"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
