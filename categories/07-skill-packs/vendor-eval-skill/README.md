# Vendor Evaluation & Build-vs-Buy Skill / 供应商评估与自建采购决策技能包

Offline build-vs-buy and SaaS vendor evaluation skill using pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线供应商评估与自建采购决策技能包，零网络调用，涵盖加权 RFP 评分矩阵、安全合规准入门禁、三年 TCO 测算、自建 vs 采购盈亏平衡分析及高管决策备忘录生成。

## Features / 核心特性
- **Weighted RFP matrix**: Normalize criterion weights, rank vendors, compute score spread, and identify key gaps.
- **Security & compliance gates**: Pass/fail checks on mandatory controls such as SSO, encryption, SOC 2, DPA, data residency, and exportability.
- **3-year TCO calculator**: Model license uplift, implementation, migration, support add-ons, and internal operations cost across Years 1–3.
- **Build-vs-buy comparator**: Estimate engineering build cost, ongoing maintenance, time-to-value penalty, and break-even year.
- **Executive decision memo**: Emit a clean Markdown memo ready for leadership approval.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `score_rfp_matrix` | Compute normalized weighted RFP scores and candidate rankings. |
| `check_compliance_gates` | Validate mandatory and conditional security/compliance controls per vendor. |
| `calculate_3yr_tco` | Calculate Year 1–3 and total 3-year cost of ownership with NPV discount option. |
| `compare_build_vs_buy` | Compare 3-year build TCO vs buy TCO and compute recommendation and break-even. |
| `render_decision_memo` | Render a Markdown executive decision memo combining matrix, gates, and TCO. |

## CLI Usage / 命令行用法
```text
python -m src.vendor_eval_skill --list-tools
python -m src.vendor_eval_skill --tool calculate_3yr_tco --args '{"option_name":"Vendor Alpha","annual_license":40000,"implementation_cost":15000}'
```

## Python API / Python 调用示例
```python
from src.vendor_eval_skill import handle_tool

res = handle_tool(
    "compare_build_vs_buy",
    {
        "build": {"eng_months": 10, "cost_per_eng_month": 15000, "annual_maintenance_cost": 45000, "time_to_value_months": 8},
        "buy": {"annual_license": 60000, "implementation_cost": 20000, "annual_ops_cost": 10000, "time_to_value_months": 2},
        "strategic_differentiator": False,
    },
)
print(res["result"]["recommendation"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
