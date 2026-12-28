# Feedback Triage QA / 缺陷反馈完备度评分

Pure Python 3.12 stdlib bug-report and support-feedback completeness grader. Verifies reproduction steps, expected vs actual behavior, version/environment details, calibrates claimed severity, and drafts concise clarifying questions for incomplete tickets.

纯 Python 3.12 标准库实现的缺陷反馈与工单完备度分诊插件。校验复现步骤、预期与实际表现、版本与环境信息，校准声明严重级别并自动生成追问清单。

## Features / 功能特性

- **Completeness Grading / 完备度评分**: Scores reports on repro steps, expected/actual contrast, version/env info, error/evidence logs, and impact statement.
- **Severity Calibration / 严重级别校准**: Flags inflated or understated severity labels based on outage, data-loss, security, or workaround signals.
- **Clarifying Question Drafts / 追问问题生成**: Produces targeted bilingual follow-up prompts for each missing field.
- **Batch Queue Health / 队列健康统计**: Computes triage-ready percentage and top missing-field bottlenecks across report batches.
- **Report Rendering / 报告渲染**: Outputs Markdown tables or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `grade_bug_report` | Score one bug report for triage completeness / 评估单份缺陷反馈完备度 |
| `calibrate_severity` | Check claimed severity vs impact signals / 校准声明严重级别与影响信号 |
| `draft_clarifying_questions` | Draft targeted follow-up questions for gaps / 为缺失字段生成追问草稿 |
| `audit_feedback_batch` | Summarize completeness across a batch of reports / 批量统计分诊就绪率 |
| `render_triage_report` | Output Markdown or JSON triage QA report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.feedback_triag_qa --list-tools
python -m src.feedback_triag_qa --tool grade_bug_report --args '{"report":{"title":"Login fails","body":"Steps: 1. Open login. Expected: dashboard. Actual: HTTP 500 on v2.4 Linux Chrome."}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "calibrate_severity",
    {"claimed_severity": "low", "body": "Production outage causing data loss for all users."},
)
print(out["result"]["suggested_severity"], out["result"]["status"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
