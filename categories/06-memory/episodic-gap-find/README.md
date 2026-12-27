# Episodic Gap Find / 情景记忆缺口与冗余分析器

Pure-Python 3.12 stdlib episodic memory timeline coverage and redundancy analyzer.
纯 Python 3.12 标准库离线情景记忆时间线缺口、上下文完整性与冗余分析插件。

- Homepage: <https://superai.fan/plugins/episodic-gap-find>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Silent Gap Detection**: Spots unexpectedly long silent intervals between episodes exceeding a threshold (in hours).
  **静默缺口检测**：识别超过阈值的异常空白时间段。
- **Bursty Duplicate Clustering**: Groups tightly spaced episodes sharing high token Jaccard similarity into duplicate bursts.
  **突发重复检测**：发现短时间窗内高度相似的重复记忆簇。
- **Context Completeness Audit**: Verifies presence of `who`, `what`, `where`, and `outcome` fields per episode and scores overall coverage.
  **上下文要素审计**：检查人物、事件、地点与结果要素缺失情况并计算完整度得分。
- **Tag Drift Analysis**: Compares tag distributions across early vs late halves of the timeline to highlight emerging and disappearing topics.
  **标签漂移分析**：对比时间线前后半段标签分布变化，识别新兴与衰减主题。
- **Consolidation Windows**: Suggests bounded time windows best suited for summarizing/compressing dense episode clusters.
  **整合窗口推荐**：定位适合执行摘要压缩的高密度记忆时间窗口。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_gaps` | Find silent time intervals exceeding `gap_hours` across episodic records. |
| `find_burst_duplicates` | Group temporally close near-duplicate episodes within `window_minutes`. |
| `audit_context` | Check missing context fields (`who`, `what`, `where`, `outcome`) per episode. |
| `analyze_tag_drift` | Compare early vs late tag distributions to detect emerging/fading tags. |
| `suggest_consolidation` | Recommend consolidation windows for dense episodic bursts. |

## CLI Usage / 命令行用法

```bash
python -m src.episodic_gap_find --list-tools
python -m src.episodic_gap_find --tool detect_gaps --args '{"episodes": [{"id": "e1", "timestamp": "2026-12-01T00:00:00Z", "what": "start"}, {"id": "e2", "timestamp": "2026-12-05T00:00:00Z", "what": "resume"}], "gap_hours": 24}'
```

## Python API Example / Python 调用示例

```python
from src.episodic_gap_find import handle_tool

episodes = [
    {"id": "e1", "timestamp": "2026-12-01T09:00:00Z", "who": "alice", "what": "deploy v1", "where": "prod", "outcome": "ok"},
    {"id": "e2", "timestamp": "2026-12-04T09:00:00Z", "who": "alice", "what": "review metrics"},
]
out = handle_tool("audit_context", {"episodes": episodes})
print(out["ok"], out["result"]["completeness_ratio"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
