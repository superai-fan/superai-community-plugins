# Agenda Timer Coach / 议程节奏与发言教练

Meeting pacing and talk-ratio coach built with pure Python 3.12 standard library. Compares planned versus actual agenda durations, calculates speaker domination Gini coefficient, flags probable overrun causes from transcripts, and scores meeting recap quality.

纯 Python 3.12 标准库实现的会议议程节奏与发言教练插件。对比计划与实际议程耗时、计算发言基尼系数、结合纪要/逐字稿识别超时成因，并对会议复盘质量打分与生成改进建议。

## Features / 功能特性

- **Agenda Pacing Analysis / 议程节奏分析**: Computes per-item variance, cumulative drift, buffer utilization, overrun/underrun flags, and adherence score.
- **Speaker Gini & Talk Ratio / 发言占比与基尼系数**: Measures speaker domination using Gini coefficient, normalized Shannon entropy, top-speaker share, and silent attendee rate.
- **Overrun Cause Diagnostics / 超时成因诊断**: Detects off-topic tangents, late starts, unresolved debates, scope expansion, monologue drift, and blockers from agenda transcripts.
- **Recap Quality Scorecard / 复盘质量评分**: Evaluates agenda coverage, action owner/deadline completeness, decision clarity, overrun acknowledgement, and next steps.
- **Coaching Report Rendering / 教练报告输出**: Generates structured Markdown or JSON pacing reports with concrete coaching actions.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `analyze_agenda_pacing` | Compare planned vs actual durations, drift, and adherence score / 对比计划与实际耗时及漂移 |
| `compute_speaker_gini` | Compute speaker talk-time share, Gini coefficient, and entropy / 计算发言占比、基尼系数与熵值 |
| `detect_overrun_causes` | Flag likely causes behind overrun agenda items / 诊断超时议题成因与建议 |
| `score_recap_quality` | Score meeting recap completeness and actionability / 评估会议复盘纪要质量 |
| `render_pacing_report` | Render combined Markdown or JSON pacing report / 输出综合 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.agenda_timer_coach --list-tools
python -m src.agenda_timer_coach --tool analyze_agenda_pacing --args '{"items":[{"title":"Intro","planned_min":5,"actual_min":8},{"title":"Roadmap","planned_min":20,"actual_min":25}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "compute_speaker_gini",
    {
        "turns": [
            {"speaker": "Alice", "duration_sec": 420},
            {"speaker": "Bob", "duration_sec": 120},
            {"speaker": "Carol", "duration_sec": 60},
        ],
        "invited_speakers": ["Alice", "Bob", "Carol", "Dan"],
    },
)
print(result["result"]["gini"], result["result"]["balance_status"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
