# Cloud & AI Resource Tag Compliance Auditor / 云与 AI 资源标签合规与漂移审计器

`superai-finops-tag-drift` is a pure Python stdlib MCP plugin for enforcing FinOps tagging policies (mandatory keys, regex patterns, allowed enums, owner tags) and detecting tag drift between inventory snapshots.

`superai-finops-tag-drift` 是一个纯 Python 标准库实现的 MCP 插件，用于校验多云与 AI 资源标签策略（必填键、正则格式、允许枚举、负责人标签），并对比前后快照检测标签漂移。

## Tools / 工具列表

1. **`evaluate_tag_policy`** — Audit resource inventories against mandatory tag rules with regex patterns, allowed enums, and owner format checks.
   - 依据必填键、正则规则与枚举值审计资源清单并量化未归属消费风险。
2. **`detect_tag_drift`** — Diff a baseline resource inventory snapshot against a current snapshot to detect removed, mutated, or newly untagged resources.
   - 对比基线与当前资源快照，识别标签删除、修改及新增未合规资源。
3. **`summarize_unallocated_risk`** — Roll up unallocated monthly spend by cloud provider, region, or resource type and rank highest-risk categories.
   - 按云厂商、区域或资源类型汇总未归属消费金额并排序高风险项。
4. **`build_remediation_checklist`** — Generate a prioritized tag-remediation action list ordered by monthly spend exposure.
   - 按月度风险敞口排序生成标签治理修复清单。

## CLI Usage / 命令行用法

```bash
python -m src.finops_tag_drift --list-tools

python -m src.finops_tag_drift --tool evaluate_tag_policy --args '{"resources":[{"id":"r1","monthly_cost_usd":200,"tags":{"owner":"alice@example.com","env":"prod"}}],"policy":[{"key":"owner","required":true},{"key":"env","required":true,"allowed":["prod","dev"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided resource inventory JSON.
