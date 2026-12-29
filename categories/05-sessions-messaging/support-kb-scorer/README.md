# Support KB Scorer / 客服工单知识库评分

Pure Python 3.12 stdlib support-thread-to-KB gap and resolution clarity scorer. Scores resolved support threads for KB publication readiness, flags repeat answered questions lacking documentation, and builds a prioritized KB authoring backlog.

纯 Python 3.12 标准库实现的客服工单转知识库质量评分与缺口排序插件。评估已结单回复的清晰度（根因、步骤、验证），识别缺乏文档的高频重复问题并生成 KB 建设优先级清单。

## Features / 功能特性

- **Resolution Clarity Scoring / 解答清晰度评分**: Evaluates root cause explanation, numbered/actionable steps, verification confirmation, and self-contained language.
- **Undocumented Repeat Detection / 未文档化高频问题**: Clusters solved threads that lack matching KB articles by token similarity.
- **KB Backlog Prioritization / 知识库补齐排序**: Ranks proposed articles using repeat volume, resolution handle time, and clarity readiness.
- **Readiness Filtering / 可发布筛选**: Distinguishes publish-ready resolutions from threads needing rewrite before entering KB.
- **Report Rendering / 报告渲染**: Outputs Markdown backlog tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `score_resolution_clarity` | Score one resolved support thread for KB readiness / 评估单条已结工单清晰度 |
| `find_undocumented_repeats` | Cluster solved threads lacking matching KB articles / 聚类缺乏文档的重复问题 |
| `prioritize_kb_backlog` | Rank KB authoring backlog by volume, time, and readiness / 按收益排序知识库补齐清单 |
| `audit_thread_kb_batch` | Summarize clarity scores and publish-ready ratio / 批量统计工单清晰度与可沉淀率 |
| `render_kb_backlog_report` | Render Markdown or JSON KB prioritization report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.support_kb_scorer --list-tools
python -m src.support_kb_scorer --tool score_resolution_clarity --args '{"thread":{"question":"API returns 401","resolution":"Root cause: expired token. 1. Refresh token in settings. 2. Confirm 200 status."}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "prioritize_kb_backlog",
    {
        "threads": [
            {"id": "T1", "question": "Reset webhook key", "resolution": "Root cause: key rotated. 1. Regenerate. 2. Verify.", "handle_min": 20},
            {"id": "T2", "question": "How to reset webhook key", "resolution": "Regenerate key in panel.", "handle_min": 15},
        ],
        "kb_articles": [],
    },
)
print(out["result"]["backlog"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
