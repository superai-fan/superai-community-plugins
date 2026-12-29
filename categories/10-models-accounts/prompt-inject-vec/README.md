# LLM Defense Coverage Scorecard / LLM 防御覆盖率评分器

Offline defensive OWASP-LLM-style control catalog and coverage scorecard built with pure Python 3.12 stdlib, zero network calls, and zero exploit payloads.

基于纯 Python 3.12 标准库的离线防御型 LLM 鲁棒性控制项与覆盖率评分插件，零网络依赖、零攻击载荷。

## Features / 核心功能

- Browse a structured catalog of defensive LLM robustness controls (`LLM01`–`LLM10` style) across input, context, tool, output, and monitoring layers.
- Score an application's declared defense posture with weighted severity coverage, maturity tier, and critical gap alerts.
- Audit declarative guardrail configuration JSON for missing schema validation, confirmation gates, privilege limits, and telemetry.
- Generate targeted QA verification checklists containing benign acceptance criteria and owner assignments.

- 浏览覆盖输入、上下文、工具、输出与监控层的防御型 LLM 鲁棒性控制项清单（`LLM01`–`LLM10` 分类）。
- 对应用已声明的防御措施进行加权覆盖率评分、成熟度定级与关键缺口告警。
- 审计声明式护栏配置 JSON 是否缺失 Schema 校验、人工确认门控、最小权限与审计遥测。
- 生成面向工程 QA 的验证清单与正向验收标准（不包含任何攻击文本）。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `list_defense_controls` | List defensive LLM robustness controls filtered by layer, severity, or category. | 按防御层、严重级别或类别查询防御控制项字典。 |
| `score_defense_coverage` | Score implemented control statuses against the catalog and flag critical gaps. | 评估已实施控制项覆盖率、成熟度与关键缺口。 |
| `audit_prompt_guardrails` | Review a declarative guardrail policy JSON for structural defense gaps. | 审计声明式护栏策略配置的结构性防御缺口。 |
| `build_qa_checklist` | Generate a benign QA verification checklist for a target deployment profile. | 按部署场景生成正向验收测试清单与责任分工。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_inject_vec --list-tools
python -m src.prompt_inject_vec --tool list_defense_controls --args '{"layer": "tool_boundary"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_defense_coverage",
    {"statuses": {"DEF-01": "implemented", "DEF-02": "partial", "DEF-05": "missing"}},
)
assert res["ok"] is True
print(res["result"]["coverage_score"], res["result"]["maturity_tier"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
