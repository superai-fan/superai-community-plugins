# Plugin Quota Guard / 插件资源配额守卫

Pure-Python 3.12 stdlib plugin marketplace resource/quota policy validator, noisy-neighbor detector, and fleet capacity simulator.
纯 Python 3.12 标准库插件市场配额治理插件，支持资源预算校验、嘈杂邻居检测、集群容量模拟与分级执行策略报告。

- Homepage: <https://superai.fan/plugins/plugin-quota-guard>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tier Quota Validation**: Validate `cpu_cores`, `memory_mb`, `timeout_sec`, `tool_count`, `loc`, and `rpm` budgets against tier ceilings (`free`, `standard`, `pro`, `enterprise`).
  **分级配额校验**：按套餐层级校验插件 CPU、内存、超时、工具数、代码量与请求速率预算。
- **Noisy-Neighbor Detection**: Identify resource-skewed plugins dominating fleet CPU, memory, or request share.
  **嘈杂邻居检测**：识别在集群资源或调用速率中占比异常突出的高消耗插件。
- **Fleet Capacity Simulation**: Estimate headroom, saturation risk, and bottleneck dimension under concurrent load.
  **集群容量模拟**：测算并发场景下各维度资源余量、瓶颈项与过载风险。
- **Tier Recommendation & Enforcement**: Recommend the minimal fitting tier and emit batch enforcement verdicts (`allow`, `throttle`, `upgrade_required`, `reject`).
  **层级推荐与批量裁决**：自动推荐匹配套餐并生成批量配额执行报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_plugin_quota` | Validate one plugin's declared resource budget against a tier ceiling. |
| `detect_noisy_neighbors` | Flag plugins consuming a disproportionate share of fleet resources. |
| `simulate_fleet_capacity` | Simulate concurrent demand against cluster CPU, memory, and RPS limits. |
| `recommend_tier` | Recommend the smallest marketplace tier fitting a plugin budget. |
| `enforce_quota_policy` | Batch-evaluate plugins and emit tiered enforcement actions. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_quota_guard --list-tools
python -m src.plugin_quota_guard --tool recommend_tier --args '{"profile": {"cpu_cores": 1.0, "memory_mb": 512, "timeout_sec": 30, "tool_count": 6, "rpm": 120}}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_quota_guard import handle_tool

out = handle_tool("validate_plugin_quota", {
    "profile": {"id": "superai-demo", "cpu_cores": 0.5, "memory_mb": 256, "timeout_sec": 20, "tool_count": 5, "rpm": 60},
    "tier": "free",
})
print(out["ok"], out["result"]["compliant"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
