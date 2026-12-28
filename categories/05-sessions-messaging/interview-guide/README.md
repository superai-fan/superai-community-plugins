# Interview Guide / 结构化面试提纲规划

Pure Python 3.12 stdlib structured competency interview planner. Curates balanced question sets within a fixed time budget, verifies signal coverage against required competencies, and screens prompts for biased, leading, or prohibited topics.

纯 Python 3.12 标准库实现的结构化胜任力面试提纲规划工具。在限定时间预算内编排均衡题库、校验目标能力信号覆盖度，并筛查引导性、偏见性或违规提问。

## Features / 功能特性

- **Time-Budget Planner / 时间预算规划**: Reserves intro and candidate Q&A buffers and packs competency questions inside `total_min`.
- **Signal Coverage Audit / 信号覆盖审计**: Flags uncovered competencies, missing scoring rubrics, and duplicate signal overlap.
- **Anti-Bias & Prohibited Question Screen / 反偏见与合规筛查**: Flags protected-class/personal prompts (age, marital status, religion, salary history) and leading phrasing.
- **Balanced Guide Assembly / 提纲自动生成**: Builds structured guides mixing behavioral, technical, and collaboration signals.
- **Report Rendering / 报告渲染**: Outputs Markdown interview plans or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `screen_question_bias` | Screen interview questions for bias or prohibited cues / 筛查偏见或违规面试问题 |
| `check_signal_coverage` | Audit competency and rubric coverage across questions / 检查能力维度与评分标准覆盖 |
| `plan_interview_budget` | Fit questions into a timed loop with intro/Q&A buffer / 按时间预算排布面试环节 |
| `build_interview_guide` | Assemble structured guide with coverage & bias checks / 构建完整结构化面试提纲 |
| `render_interview_guide` | Render Markdown guide or JSON payload / 输出 Markdown 或 JSON 提纲 |

## CLI Usage / 命令行用法

```bash
python -m src.interview_guide --list-tools
python -m src.interview_guide --tool screen_question_bias --args '{"questions":["Describe a debugging outage you led.","Are you planning to have children soon?"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "build_interview_guide",
    {
        "role": "Backend Engineer",
        "total_min": 60,
        "required_competencies": ["system_design", "debugging", "collaboration"],
        "questions": [
            {"competency": "system_design", "text": "Design a rate limiter.", "minutes": 20, "rubric": "Trade-offs & scale"},
            {"competency": "debugging", "text": "Walk through a prod incident.", "minutes": 15, "rubric": "Hypothesis testing"},
            {"competency": "collaboration", "text": "Tell me about resolving a design disagreement.", "minutes": 12, "rubric": "Listening & alignment"},
        ],
    },
)
print(out["result"]["coverage"]["coverage_ratio"], out["result"]["budget"]["remaining_min"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
