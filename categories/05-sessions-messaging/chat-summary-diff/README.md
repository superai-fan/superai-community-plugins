# Chat Summary Diff / 对话滚动摘要审计

Pure Python 3.12 stdlib auditor for incremental rolling summaries vs full conversation transcripts. Flags dropped facts, numeric drift, ungrounded numbers, polarity flips, and compression-ratio quality across summary iterations.

纯 Python 3.12 标准库实现的滚动摘要与对话原文差异审计插件。检测遗漏事实、数值漂移、无依据新增数字、极性翻转与多轮压缩质量。

## Features / 功能特性

- **Salient Fact Extraction / 关键事实提取**: Extracts decisions, numbers/units, dates, and polarity from bilingual EN/ZH text.
- **Coverage Audit / 覆盖率审计**: Checks retained vs dropped facts and calculates compression ratio.
- **Drift & Flip Detection / 漂移与翻转检测**: Flags numeric drift, ungrounded numbers, and allow/forbid polarity inversions.
- **Compression Scoring / 压缩质量评分**: Balances brevity target range with retention and fidelity.
- **Iterative Audit Report / 多轮审计报告**: Emits Markdown or JSON reports across rolling summary revisions.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_salient_facts` | Extract decisions, dates, numbers, and polarity / 提取决策、日期、数字与极性 |
| `audit_summary_coverage` | Audit dropped facts and retention vs source transcript / 审计摘要覆盖率与遗漏 |
| `detect_summary_drift` | Detect numeric drift, ungrounded numbers, and polarity flips / 检测漂移与极性翻转 |
| `score_compression_quality` | Score compression ratio, retention, and fidelity / 评估压缩比与保真度 |
| `render_summary_audit_report` | Render Markdown or JSON iterative audit report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.chat_summary_diff --list-tools
python -m src.chat_summary_diff --tool audit_summary_coverage --args '{"transcript":"Decision: set timeout to 30s by 2026-12-30.","summary":"Timeout set to 30s."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "detect_summary_drift",
    {
        "source_text": "We decided to allow retries with timeout 30s.",
        "summary_text": "We decided to forbid retries with timeout 60s.",
    },
)
print(out["result"]["drift_count"], out["result"]["polarity_flips"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
