# Topic Drift Watch / 对话跑题与目标偏移监控器

Pure-Python 3.12 stdlib multi-turn conversation drift detector, coherence scorer, and goal-refocusing prompt generator.
纯 Python 3.12 标准库多轮对话目标偏移检测、连贯度评分与主线拉回提示插件。

- Homepage: <https://superai.fan/plugins/topic-drift-watch>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Goal-Anchored Similarity Curve**: Computes turn-by-turn and rolling-window bilingual TF-IDF cosine similarity against the original objective and optional anchor keywords.
  **目标锚定相似度曲线**：逐轮及滑动窗口计算与初始目标的双语 TF-IDF 余弦相似度。
- **Off-Topic Excursion Spans**: Groups consecutive low-similarity turns into excursion windows with peak drift depth and dominant detour terms.
  **跑题区间聚合**：将连续低相关轮次聚合为跑题片段并提取偏离关键词。
- **Coherence Scoring**: Summarizes overall goal adherence, drift percentage, return-to-topic events, and grade.
  **连贯度评分**：输出目标聚焦度、偏移占比与回归次数统计。
- **Refocusing Prompts & Reports**: Generates concise EN/ZH refocusing prompts referencing original objective terms and renders Markdown/JSON reports.
  **拉回主线提示与报告**：生成双语引导话术并导出 Markdown 或 JSON 报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `monitor_topic_drift` | Compute similarity curve, excursion spans, and coherence score against an objective. |
| `detect_excursions` | Return contiguous off-topic turn spans with detour keywords. |
| `suggest_refocus_prompt` | Generate a polite EN/ZH refocusing prompt anchored to the original goal. |
| `compare_window_coherence` | Compare drift metrics across two conversation segments or runs. |
| `render_drift_report` | Format a drift monitoring result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.topic_drift_watch --list-tools
python -m src.topic_drift_watch --tool monitor_topic_drift --args '{"objective": "Optimize postgres query latency", "turns": [{"content": "Check postgres index latency"}, {"content": "Order pizza for lunch"}]}'
```

## Python API Example / Python 调用示例

```python
from src.topic_drift_watch import handle_tool

out = handle_tool(
    "monitor_topic_drift",
    {
        "objective": "Plan Q3 API migration milestones",
        "turns": [
            {"speaker": "Alice", "content": "Q3 API migration schema checklist."},
            {"speaker": "Bob", "content": "Favorite coffee beans and espresso grinders."},
        ],
    },
)
print(out["ok"], out["result"]["coherence_score"], out["result"]["excursion_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
