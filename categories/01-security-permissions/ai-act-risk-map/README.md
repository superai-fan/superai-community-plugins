# EU AI Act Risk-Tier & Governance Mapper / 欧盟 AI 法案风险分级与治理映射器

Offline EU AI Act risk-tier classifier and governance checklist toolkit built with pure Python 3.12 standard library. Classifies AI systems into `prohibited`, `high_risk`, `limited`, or `minimal` tiers, emits transparency/GPAI obligations, checks conformity readiness, and computes weighted governance scores. Zero network calls.

基于纯 Python 3.12 标准库的离线欧盟 AI 法案风险分级与治理核查工具：将 AI 系统划分为 `prohibited`/`high_risk`/`limited`/`minimal` 四级，输出透明度与通用模型义务、合格评定核查表及加权治理评分，零网络调用。

## Features / 核心功能

- **4-Tier Risk Classification**: Detect prohibited practices (subliminal manipulation, social scoring, untargeted facial scraping), Annex III high-risk domains, transparency-scoped limited systems, and minimal-risk uses.
- **Transparency & GPAI Obligations**: Map user-disclosure, synthetic-media labeling, technical-doc, and systemic-risk model rules.
- **Conformity Checklist**: Score risk management, data governance, technical docs, logging, human oversight, robustness, and post-market monitoring.
- **Portfolio Governance Rollup**: Classify and rank multiple AI systems across an organization by risk tier and compliance readiness.
- **Remediation Roadmap**: Prioritize missing obligations blocking deployment or conformity assessment.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `classify_ai_system` | Classify an AI system into EU AI Act risk tier / 判定 AI 系统法案风险等级 |
| `get_tier_obligations` | List statutory obligations for a risk tier or GPAI / 获取风险等级对应的法定义务 |
| `score_conformity` | Score readiness against conformity checklist items / 评估合格评定准备度评分 |
| `audit_ai_portfolio` | Aggregate risk tiers and gaps across AI systems / 汇总多 AI 系统风险与合规缺口 |
| `generate_governance_plan` | Emit prioritized deployment-readiness checklist / 生成部署前治理整改清单 |

## CLI Usage / 命令行用法

```bash
python -m src.ai_act_risk_map --list-tools
python -m src.ai_act_risk_map --tool classify_ai_system --args '{"system":{"name":"resume-ranker","domain":"employment","automated_decision":true}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_conformity",
    {
        "tier": "high_risk",
        "controls": {"risk_management_system": True, "human_oversight": True, "technical_documentation": True},
    },
)
print(res["ok"], res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
