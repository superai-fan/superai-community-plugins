# Multi-Tenant Token Quota Allocator / 多租户 Token 配额切分与借调器

`superai-token-quota-split` is a pure Python stdlib MCP plugin for allocating shared RPM, TPM, or dollar quota pools across teams/tenants using weighted fair-share, guaranteed minimum floors, elastic burst borrowing, and starvation/fairness auditing.

`superai-token-quota-split` 是一个纯 Python 标准库实现的 MCP 插件，用于通过加权公平共享、保底额度与空闲借调机制分配多租户共享配额池，并计算 Jain 公平性指数与饥饿风险。

## Tools / 工具列表

1. **`allocate_weighted_quotas`** — Compute base guaranteed floors plus weighted fair-share allocations from a total RPM/TPM/USD pool, flagging over-committed floor configurations.
   - 计算各租户保底配额与加权公平分配额，并检测保底总和超额承诺。
2. **`simulate_burst_borrowing`** — Given live demand per tenant, redistribute idle slack from under-utilizing tenants to bursting tenants respecting optional max-borrow caps.
   - 根据实时需求将空闲租户的剩余额度弹性借调给突发租户，支持借调上限约束。
3. **`audit_quota_starvation`** — Evaluate historical tenant fulfillment ratios and compute Jain's fairness index, identifying starved or hogging tenants.
   - 审计历史配额满足率与 Jain 公平性指数，定位长期饥饿或挤占资源的租户。
4. **`rebalance_pool_plan`** — Produce a recommended quota weight and floor update based on observed demand while preserving total pool invariants.
   - 依据实际用量分布给出保持总额不变的权重与保底额重平衡建议。

## CLI Usage / 命令行用法

```bash
python -m src.token_quota_split --list-tools

python -m src.token_quota_split --tool allocate_weighted_quotas --args '{"total_pool":1000000,"tenants":[{"id":"core","weight":3,"floor":200000},{"id":"labs","weight":1,"floor":100000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied tenant quota configurations.
