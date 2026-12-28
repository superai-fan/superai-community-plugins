# Feedback Cluster AI / 用户反馈聚类分诊器

Pure-Python 3.12 stdlib offline user feedback deduplicator, TF-IDF theme clusterer, sentiment/severity classifier, and triage digest generator.
纯 Python 3.12 标准库离线用户反馈去重、TF-IDF 主题聚类、情感/严重度分类与分诊摘要插件。

- Homepage: <https://superai.fan/plugins/feedback-cluster-ai>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Near-Duplicate Collapse**: Deduplicates repeated support reports using bilingual token/CJK-bigram Jaccard similarity while tracking merged report counts.
  **相似工单去重**：使用双语词/中文二元组相似度合并重复反馈并累计频次。
- **Theme, Severity & Sentiment**: Clusters reports via TF-IDF cosine similarity and tags severity (`critical`/`high`/`medium`/`low`) and sentiment polarity (`negative`/`neutral`/`positive`).
  **主题、严重度与情感分析**：按 TF-IDF 聚类并识别严重等级与情感倾向。
- **Rising Pain-Point Trends**: Compares baseline vs recent windows to highlight surging issue themes.
  **痛点趋势检测**：对比历史窗口与近期窗口识别飙升主题。
- **Prioritized Triage Digest**: Ranks clusters by weighted impact score and renders Markdown or JSON triage digests.
  **优先级分诊简报**：按综合影响分排序并输出 Markdown 或 JSON 报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `deduplicate_feedback` | Collapse near-duplicate feedback reports with Jaccard similarity. |
| `cluster_feedback` | Group feedback reports into TF-IDF theme clusters with severity and sentiment. |
| `classify_sentiment_severity` | Score sentiment polarity and severity tier for a single feedback item. |
| `detect_rising_pain_points` | Compare previous and recent feedback batches to detect surging themes. |
| `generate_triage_digest` | Render a prioritized Markdown or JSON triage digest from feedback clusters. |

## CLI Usage / 命令行用法

```bash
python -m src.feedback_cluster_ai --list-tools
python -m src.feedback_cluster_ai --tool classify_sentiment_severity --args '{"text": "Checkout crashes every time I click pay!"}'
```

## Python API Example / Python 调用示例

```python
from src.feedback_cluster_ai import handle_tool

out = handle_tool(
    "cluster_feedback",
    {
        "items": [
            {"id": "1", "text": "Login timeout error on mobile app"},
            {"id": "2", "text": "Mobile login keeps timing out"},
            {"id": "3", "text": "Love the new dark mode dashboard"},
        ],
    },
)
print(out["ok"], out["result"]["cluster_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
