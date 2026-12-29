# Ticket Dedupe Rank / 工单去重与突发关联

Pure Python 3.12 stdlib duplicate-ticket ranking and incident-burst linker. Scores pairwise ticket similarity with character-trigram Jaccard, BM25 token overlap, and exact error-code boosts, then groups duplicate queues into safe merge plans.

纯 Python 3.12 标准库实现的客服工单去重排序与突发故障关联插件。融合字符三元组 Jaccard、BM25 词项重叠与错误码精确加权计算相似度，识别突发波峰并生成合并建议。

## Features / 功能特性

- **Hybrid Pair Scoring / 混合相似度打分**: Combines char-trigram Jaccard, symmetric BM25 relevance, and exact error-code / HTTP-status boost.
- **Duplicate Queue Ranking / 重复工单排序**: Finds candidate duplicate pairs across bilingual EN/ZH ticket corpora and groups clusters with union-find.
- **Incident Burst Detection / 突发波峰识别**: Buckets timestamped tickets into configurable time windows to flag spikes and dominant error codes.
- **Canonical Merge Planner / 主工单合并计划**: Picks a canonical parent ticket per cluster (priority/earliest/detail) and outputs dry-run merge actions.
- **Report Rendering / 报告生成**: Exports combined Markdown or JSON dedupe summaries.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `score_ticket_pair` | Score pairwise similarity with trigram, BM25, and error-code boost / 计算双工单混合相似度 |
| `find_duplicate_tickets` | Rank duplicate pairs and build ticket clusters / 检索重复工单对与聚类 |
| `detect_incident_bursts` | Detect time-window ticket spikes and dominant error codes / 检测突发故障时间窗 |
| `plan_queue_merges` | Select canonical tickets and plan queue merges / 规划主工单合并队列 |
| `render_dedupe_report` | Output Markdown or JSON dedupe & burst report / 输出 Markdown 或 JSON 去重报告 |

## CLI Usage / 命令行用法

```bash
python -m src.ticket_dedupe_rank --list-tools
python -m src.ticket_dedupe_rank --tool find_duplicate_tickets --args '{"tickets":[{"id":"T1","title":"API 502 error","body":"ERR_GATEWAY_502 on login"},{"id":"T2","title":"Login returns 502","body":"Seeing ERR_GATEWAY_502 timeout"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "score_ticket_pair",
    {
        "ticket_a": {"id": "T1", "title": "Checkout 502", "body": "ERR_GATEWAY_502 on payment"},
        "ticket_b": {"id": "T2", "title": "Payment 502 timeout", "body": "Got ERR_GATEWAY_502"},
    },
)
print(result["result"]["score"], result["result"]["verdict"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
