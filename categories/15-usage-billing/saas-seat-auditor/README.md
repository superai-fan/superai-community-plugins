# SaaS Seat Utilization & Renewal Auditor / SaaS 席位利用率与续费审计器

`superai-saas-seat-auditor` is a pure Python stdlib MCP plugin for auditing SaaS seat utilization, reclaiming dormant licenses, downgrading underused tiers, detecting overlapping subscriptions, and modeling annual renewal negotiations.

`superai-saas-seat-auditor` 是一个纯 Python 标准库实现的 MCP 插件，用于审计 SaaS 席位利用率、回收休眠许可证、推荐档位降级、识别重叠订阅工具并建模年度续费议价收益。

## Tools / 工具列表

1. **`audit_seat_utilization`** — Classify assigned seats into `active`, `light`, `dormant`, or `never_used` based on inactivity windows, returning license waste and reclaim candidates.
   - 根据未活跃天数将席位划分为活跃、轻度、休眠与从未使用，输出浪费金额与回收清单。
2. **`recommend_tier_downgrades`** — Match each seat's actual feature usage against tier definitions to recommend safe downgrades without blocking essential capabilities.
   - 对比席位实际功能使用情况与档位能力表，给出安全降级建议与月/年节省额。
3. **`detect_overlapping_tools`** — Group subscriptions with overlapping capabilities (e.g., video conferencing, notes, project tracking) and estimate consolidation savings.
   - 识别功能重叠的订阅工具并估算整合后的年度节省收益。
4. **`model_renewal_savings`** — Combine reclaim, downgrade, consolidation, and optional annual-commit/negotiation discounts into a renewal negotiation brief.
   - 综合回收、降级、整合及续费折扣，生成年度续费节省模型与议价摘要。

## CLI Usage / 命令行用法

```bash
python -m src.saas_seat_auditor --list-tools

python -m src.saas_seat_auditor --tool audit_seat_utilization --args '{"seats":[{"user":"u1","app":"collab","monthly_cost_usd":20,"days_since_login":75},{"user":"u2","app":"collab","monthly_cost_usd":20,"days_since_login":2}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Runs locally on caller-supplied seat usage JSON records.
