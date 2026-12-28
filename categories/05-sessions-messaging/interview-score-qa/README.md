# Interview Score QA / 访谈与面试评分质检器

Pure-Python 3.12 stdlib structured interview rubric scorer, interviewer question-bias linter, and panel calibration analyzer.
纯 Python 3.12 标准库结构化访谈与面试证据映射、提问质量/偏见检测及评委校准分析插件。

- Homepage: <https://superai.fan/plugins/interview-score-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Competency Evidence Mapping**: Matches transcript turns to rubric competency keywords and surfaces verifiable supporting quotes.
  **胜任力证据映射**：将访谈原话关联到评分维度并保留可溯源引用。
- **Question Hygiene & Bias Linting**: Flags leading (`don't you agree`), double-barreled (`A and B?`), closed yes/no, and prohibited demographic/personal-life probes.
  **提问规范与偏见检测**：识别诱导性、复合式、闭合是非题及不合规个人隐私追问。
- **Panel Calibration Variance**: Computes per-competency mean, range, standard deviation, and high-disagreement calibration alerts across multiple reviewers.
  **评委校准方差分析**：计算多评委评分分歧度并标记需复议维度。
- **Weighted Rubric Scoring & Export**: Aggregates weighted competency scores and exports Markdown or JSON interview QA summaries.
  **加权评分与报告导出**：输出加权总分及 Markdown 或 JSON 汇总报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_interview_questions` | Lint interviewer questions for leading, double-barreled, closed, or biased phrasing. |
| `map_competency_evidence` | Map transcript quotes to rubric competencies and flag uncovered dimensions. |
| `compute_panel_calibration` | Calculate mean, std dev, and disagreement flags across multi-interviewer scores. |
| `score_interview_rubric` | Compute weighted overall score, recommendation band, and evidence coverage. |
| `render_interview_qa_report` | Format a question audit or rubric scorecard as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.interview_score_qa --list-tools
python -m src.interview_score_qa --tool audit_interview_questions --args '{"questions": ["Dont you agree our roadmap is great?", "Tell me about a conflict you resolved."]}'
```

## Python API Example / Python 调用示例

```python
from src.interview_score_qa import handle_tool

out = handle_tool(
    "compute_panel_calibration",
    {
        "ratings": [
            {"interviewer": "Alice", "scores": {"design": 4, "comms": 4}},
            {"interviewer": "Bob", "scores": {"design": 2, "comms": 4}},
        ],
    },
)
print(out["ok"], out["result"]["flagged_competencies"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
