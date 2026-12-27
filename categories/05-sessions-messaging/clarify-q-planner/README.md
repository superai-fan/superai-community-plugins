# Clarifying Question Planner / 需求澄清追问规划器

Pure-Python 3.12 stdlib ambiguity detector and prioritized clarifying-question generator for underspecified requests and tickets.
纯 Python 3.12 标准库需求模糊度检测与高优先级澄清追问规划插件。

- Homepage: <https://superai.fan/plugins/clarify-q-planner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **7-Dimension Ambiguity Scoring**: Audits scope, constraints, success metrics, output format, deadline, audience, and edge-case handling across EN/ZH text.
  **七维模糊度评分**：检测范围、约束、验收指标、输出格式、截止时间、受众及边界条件是否明确。
- **Vague Quantifier Detection**: Flags subjective terms (`fast`, `soon`, `better`, `some`, `尽快`, `更好`, `一些`) that need measurable definitions.
  **模糊修饰词识别**：标记需要量化的主观表述。
- **Ranked Clarifying Questions**: Produces top-K concise EN or ZH clarifying questions ordered by ambiguity impact.
  **追问优先级排序**：生成按影响力排序的双语澄清问题清单。
- **Clarification Intake Rendering**: Checks whether follow-up answers resolve prior gaps and renders Markdown/JSON intake checklists.
  **回答核验与清单输出**：比对补充答复核销缺口并导出 Markdown 或 JSON 清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_request_ambiguity` | Score ambiguity across 7 specification dimensions and flag vague phrases. |
| `plan_clarifying_questions` | Generate top-K ranked EN/ZH clarifying questions for a request. |
| `check_clarification_resolution` | Compare initial request plus user answers to report remaining gaps. |
| `detect_vague_terms` | Extract unquantified/subjective words needing concrete bounds. |
| `render_intake_checklist` | Export ambiguity scorecard and ranked questions as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.clarify_q_planner --list-tools
python -m src.clarify_q_planner --tool plan_clarifying_questions --args '{"request": "Make the dashboard faster soon.", "top_k": 3}'
```

## Python API Example / Python 调用示例

```python
from src.clarify_q_planner import handle_tool

out = handle_tool(
    "score_request_ambiguity",
    {"request": "Build a report for finance by 2026-05-15 in CSV format with latency under 2s."},
)
print(out["ok"], out["result"]["ambiguity_score"], out["result"]["readiness_grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
