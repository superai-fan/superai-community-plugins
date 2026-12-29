# Registry Governance Policy Gate / 插件市场治理策略门禁器

Pure-Python 3.12 stdlib declarative governance policy evaluator supporting licenses, LOC/test floors, execution modes, category caps, and exception waivers.
纯 Python 3.12 标准库离线插件市场治理门禁插件，支持声明式策略规则校验、分类容量上限与带到期日的豁免管理。

- Homepage: <https://superai.fan/plugins/registry-policy-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Policy Evaluation**: Check allowed licenses, modes, LOC/test bounds, bilingual docs, and zero-RED signals with active waiver support.
  **策略门禁校验**：按策略对象逐条裁决并自动应用有效豁免。
- **Waiver Hygiene Audit**: Catch expired waivers, missing approvers, missing reasons, and blanket wildcard rules.
  **豁免治理审计**：拦截过期豁免、缺少审批人与通配符豁免。
- **Category Caps & Batch Report**: Enforce per-category count limits and render Markdown governance reports.
  **分类上限与汇总报告**：检测超量分类并输出结构化治理报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_plugin_policy` | Evaluate one plugin against governance policy rules and waivers. |
| `validate_policy_waivers` | Audit exception waivers for expiry, approvers, and wildcard misuse. |
| `evaluate_category_caps` | Check per-category plugin counts against declared caps. |
| `batch_enforce_policy` | Batch-evaluate a catalog returning `pass`, `waived`, and `fail` counts. |
| `render_governance_report` | Render a Markdown governance enforcement report. |

## CLI Usage / 命令行用法

```bash
python -m src.registry_policy_qa --list-tools
python -m src.registry_policy_qa --tool evaluate_plugin_policy --args '{"plugin": {"id": "superai-demo", "license": "MIT", "execution_mode": "local_bridge", "effective_loc": 280, "test_count": 8, "bilingual_docs": true, "red_findings": 0}}'
```

## Python API Example / Python 调用示例

```python
from src.registry_policy_qa import handle_tool

p = {"id": "superai-demo", "license": "MIT", "execution_mode": "local_bridge", "effective_loc": 300, "test_count": 8, "bilingual_docs": True, "red_findings": 0}
out = handle_tool("evaluate_plugin_policy", {"plugin": p})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
