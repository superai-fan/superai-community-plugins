# Customer Churn QA / 客户流失信号提取器

Pure Python 3.12 stdlib churn-risk indicator extractor for support and customer-call transcripts. Detects competitor mentions, budget freezes, adoption drops, executive sponsor departures, and explicit cancellation intent, then pairs concrete save-play actions.

纯 Python 3.12 标准库实现的客户流失风险信号提取插件。识别竞品提及、预算缩减、使用率下滑、关键推动者离职与显式退订意向，并推荐可执行挽留策略。

## Features / 功能特性

- **Churn Signal Extraction / 流失信号提取**: Scans bilingual EN/ZH transcripts across 6 risk categories with evidence excerpts.
- **Competitor Mention Tracking / 竞品提及追踪**: Captures comparison/migration cues and optional caller-supplied competitor names.
- **Renewal Risk Scoring / 续约风险评分**: Combines weighted signals and positive expansion offsets into a 0-100 risk score and tier (`low`/`medium`/`high`/`critical`).
- **Save-Play Recommendations / 挽留动作推荐**: Generates prioritized retention playbooks matched to the specific detected risk drivers.
- **Account Risk Report / 账户风险报告**: Outputs Markdown briefings or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_churn_signals` | Extract weighted churn indicators and evidence excerpts / 提取流失风险信号与证据摘录 |
| `score_account_churn_risk` | Compute 0-100 churn risk score with expansion offsets / 计算账户流失风险分与等级 |
| `recommend_save_plays` | Map detected signals to prioritized save plays / 根据风险因子推荐挽留策略 |
| `batch_rank_accounts` | Rank multiple accounts by urgency for CS review / 批量排序高风险客户账户 |
| `render_churn_report` | Output Markdown or JSON account risk briefing / 输出 Markdown 或 JSON 风险简报 |

## CLI Usage / 命令行用法

```bash
python -m src.customer_churn_qa --list-tools
python -m src.customer_churn_qa --tool score_account_churn_risk --args '{"transcript":"Our champion left and budget was cut; evaluating AcmeCorp before renewal."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "recommend_save_plays",
    {"transcript": "Usage dropped this quarter and we are evaluating alternatives.", "competitors": ["RivalCloud"]},
)
print(out["result"]["plays"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
