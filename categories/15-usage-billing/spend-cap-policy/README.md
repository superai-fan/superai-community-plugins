# Org/Project AI Spend Cap & Approval Policy / 组织与项目级 AI 消费限额策略引擎

`superai-spend-cap-policy` is a pure Python stdlib MCP plugin for evaluating hierarchical org/team/project spend caps (soft warning, throttle, hard block), daily burn velocity throttles, temporary override approvals, and projected budget exhaustion dates.

`superai-spend-cap-policy` 是一个纯 Python 标准库实现的 MCP 插件，用于执行组织/团队/项目多级消费限额策略（软告警、速率节流、硬拦截）、临时超额审批校验与预算耗尽日期预测。

## Tools / 工具列表

1. **`evaluate_spend_decision`** — Evaluate whether a proposed AI request should be `allow`, `allow_with_warning`, `throttle`, or `block` across org, team, and project caps plus active overrides.
   - 综合组织、团队、项目三级额度与有效临时审批，裁决请求放行、告警放行、节流或硬拦截。
2. **`validate_policy_hierarchy`** — Check cap configurations for inconsistencies such as child hard caps exceeding parent limits, soft caps above hard caps, or missing daily velocity guards.
   - 校验策略层级一致性：子级硬上限不得超过父级、软限额不得高于硬限额。
3. **`forecast_cap_exhaustion`** — Project exhaustion dates and remaining runway days for every org/team/project scope based on recent daily burn rate.
   - 根据近期日均消耗速度预测各层级限额的剩余可用天数与耗尽日期。
4. **`review_override_request`** — Score a temporary cap-override request against risk thresholds, max duration, and required approver roles, returning approval workflow routing.
   - 评估临时提额申请的风险等级、时长与所需审批角色。

## CLI Usage / 命令行用法

```bash
python -m src.spend_cap_policy --list-tools

python -m src.spend_cap_policy --tool evaluate_spend_decision --args '{"estimated_cost_usd":12.5,"scopes":[{"level":"org","id":"acme","mtd_spend_usd":800,"soft_cap_usd":900,"hard_cap_usd":1000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All policy decisions run locally on caller-provided spend snapshots.
