# Postmortem Miner / 事故复盘语料分析器

Pure Python 3.12 stdlib multi-incident postmortem corpus analyzer. Tags recurring root-cause patterns, detects repeat-failure `(service, cause)` pairs, calculates MTTR trends across periods, and ranks systemic reliability risks.

纯 Python 3.12 标准库实现的多起事故复盘语料分析插件。自动标注高频根因、识别反复出现故障的服务与根因组合、统计 MTTR 趋势并对系统性可靠性风险排序。

## Features / 功能特性

- **Root-Cause Tagging / 根因标签提取**: Classifies bilingual EN/ZH incident narratives across 8 root-cause categories (config drift, deploy regression, capacity, dependency, DB/lock, cert/auth, network, human/process).
- **Repeat-Failure Pair Finder / 重复故障组合识别**: Finds recurring `(service, root_cause)` pairs indicating chronic unresolved weaknesses.
- **MTTR Trend Tracking / MTTR 趋势统计**: Computes mean, median, p90 MTTR, and period-over-period improvement/regression deltas.
- **Systemic Risk Ranking / 系统性风险排序**: Weights frequency, severity, and recovery duration to rank top reliability investments.
- **Executive Digest Report / 综合报告**: Outputs Markdown tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `tag_root_causes` | Classify postmortem narratives into root-cause tags / 标注事故复盘根因标签 |
| `find_repeat_failure_pairs` | Detect recurring service + root-cause pairs / 识别反复故障的服务与根因组合 |
| `compute_mttr_trends` | Compute MTTR mean/median/p90 and period trend / 计算 MTTR 统计与趋势变化 |
| `rank_systemic_risks` | Rank systemic risks by frequency, severity, and MTTR / 按综合风险分排序系统性隐患 |
| `render_postmortem_report` | Output Markdown or JSON corpus analysis report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.postmortem_miner --list-tools
python -m src.postmortem_miner --tool rank_systemic_risks --args '{"incidents":[{"id":"I1","service":"auth","mttr_min":45,"severity":"sev1","summary":"Bad config rollout caused outage."}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "compute_mttr_trends",
    {
        "incidents": [
            {"id": "I1", "date": "2026-10-05", "mttr_min": 60},
            {"id": "I2", "date": "2026-11-12", "mttr_min": 30},
        ]
    },
)
print(out["result"]["overall"]["mean_mttr_min"], out["result"]["trend"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
