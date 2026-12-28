# FAQ Drift Watch / FAQ知识漂移监测

Pure Python 3.12 stdlib question-vs-FAQ drift monitor. Identifies rising uncovered user intents, stale FAQ terminology, declining match confidence between baseline and recent periods, and concrete article refresh recommendations.

纯 Python 3.12 标准库实现的实时提问与 FAQ 知识库漂移监测插件。识别新增未覆盖意图、过时术语、匹配置信度下降并输出词条更新建议。

## Features / 功能特性

- **Question-to-FAQ Matching / 提问匹配打分**: Scores bilingual EN/ZH queries against FAQ titles/questions/answers with Jaccard + overlap metrics.
- **Uncovered Intent Clustering / 未覆盖意图聚类**: Groups unmatched questions into recurring clusters to prioritize new FAQ articles.
- **Confidence Drift Tracking / 置信度漂移监测**: Compares baseline vs recent match scores to flag knowledge degradation.
- **Stale Terminology Check / 过时术语检测**: Flags FAQ articles referencing deprecated terms or lacking live user vocabulary.
- **Refresh Report / 更新报告**: Generates prioritized Markdown or JSON update roadmaps.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `match_questions_to_faq` | Match live questions against FAQ entries with confidence scores / 匹配提问与 FAQ 并打分 |
| `find_uncovered_intents` | Cluster unmatched questions into rising intent gaps / 聚类未覆盖意图缺口 |
| `detect_confidence_drift` | Compare baseline vs recent FAQ match confidence / 对比基线与近期匹配漂移 |
| `flag_stale_faq_terms` | Detect deprecated terms or vocabulary gaps in FAQ entries / 识别过时术语与词汇缺口 |
| `render_drift_report` | Output prioritized Markdown or JSON drift report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.faq_drift_watch --list-tools
python -m src.faq_drift_watch --tool match_questions_to_faq --args '{"faqs":[{"id":"F1","question":"How to reset password?","answer":"Use account settings."}],"questions":["How do I reset my password?"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "flag_stale_faq_terms",
    {
        "faqs": [{"id": "F1", "question": "How to use LegacyAuth?", "answer": "Enable LegacyAuth token."}],
        "deprecated_terms": ["LegacyAuth"],
    },
)
print(out["result"]["stale_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
