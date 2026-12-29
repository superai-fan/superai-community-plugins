# Transcript QA Evaluator / 会话质检评分器

Pure-Python 3.12 stdlib multi-turn conversation quality rubric evaluator and coaching report generator.
纯 Python 3.12 标准库多轮会话质量评分与改进建议生成插件。

- Homepage: <https://superai.fan/plugins/transcript-qa-eval>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Dimension QA Rubric**: Scores turn balance, unresolved questions, repetition/n-gram looping, hedging density, guideline adherence, escalation signals, and latency.
  **多维质检量表**：从轮次平衡、未答问题、重复循环、模糊措辞密度、规范遵循、升级信号与响应延迟七个维度评分。
- **Bilingual Loop & Escalation Detection**: Supports EN/ZH n-gram repetition, near-duplicate turn detection, and tiered frustration/escalation rules.
  **双语循环与升级检测**：支持中英文 n-gram 重复、相邻相似回复及分级情绪升级信号检测。
- **Latency Percentiles**: Computes `p50`, `p90`, `p95`, `p99`, mean, min, max, and SLA breach counts from `latency_ms` or ISO timestamps.
  **延迟分位统计**：支持从 `latency_ms` 或 ISO 时间戳计算分位数与超时次数。
- **Coaching Reports**: Converts structured scorecards into prioritized Markdown or JSON coaching plans.
  **改进报告生成**：将评分卡转换为带优先级的 Markdown 或 JSON 辅导报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_transcript` | Score a multi-turn conversation transcript and emit a full QA scorecard. |
| `detect_repetition_loops` | Identify repeated n-grams and near-duplicate turn loops. |
| `analyze_latency` | Compute response latency percentiles and SLA breach counts. |
| `detect_escalations` | Detect EN/ZH escalation, frustration, and compliance signals. |
| `generate_coaching_report` | Render a prioritized Markdown or JSON coaching report from a scorecard or transcript. |

## CLI Usage / 命令行用法

```bash
python -m src.transcript_qa_eval --list-tools
python -m src.transcript_qa_eval --tool analyze_latency --args '{"messages": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello", "latency_ms": 820}]}'
```

## Python API Example / Python 调用示例

```python
from src.transcript_qa_eval import handle_tool

out = handle_tool(
    "evaluate_transcript",
    {
        "messages": [
            {"role": "user", "content": "How do I reset my password?"},
            {"role": "assistant", "content": "Step 1: Open Settings. Step 2: Select Reset Password.", "latency_ms": 950},
        ],
    },
)
print(out["ok"], out["result"]["overall_score"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
