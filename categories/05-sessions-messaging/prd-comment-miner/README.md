# PRD Comment Miner / PRD评审评论汇总器

Pure Python 3.12 stdlib synthesizer for PRD and design-doc review comments. Separates resolved, open, and blocking feedback, groups discussions by section, flags stale unresolved threads, and computes ship-readiness verdicts.

纯 Python 3.12 标准库实现的 PRD 与设计文档评审评论汇总插件。自动区分已解决、待处理与阻塞项，按章节聚合讨论、识别逾期未决线程并给出上线就绪判定。

## Features / 功能特性

- **Comment Classification / 评论状态分类**: Categorizes comments as `blocking`, `open`, or `resolved` using bilingual cues and explicit status fields.
- **Section Grouping / 章节聚合**: Rolls up feedback volume, open counts, and blocker density per PRD section.
- **Stale Thread Detection / 陈旧讨论检测**: Flags unresolved comments exceeding age threshold (`stale_days`, default 5 days).
- **Ship-Readiness Gate / 发布就绪评估**: Computes readiness score (0-100) and `ready`, `conditional`, or `blocked` gate verdict.
- **Review Summary Report / 评审报告输出**: Exports Markdown checklists or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `classify_review_comments` | Classify comments into blocking, open, or resolved / 分类阻塞、待处理与已解决评论 |
| `group_comments_by_section` | Roll up comment stats and blockers per section / 按章节汇总评论统计 |
| `flag_stale_threads` | Identify unresolved threads exceeding age threshold / 识别超期未决评论线程 |
| `score_ship_readiness` | Compute PRD sign-off score and ready/conditional/blocked verdict / 评估发布就绪度 |
| `render_prd_review_report` | Render Markdown or JSON PRD review synthesis / 输出 Markdown 或 JSON 汇总报告 |

## CLI Usage / 命令行用法

```bash
python -m src.prd_comment_miner --list-tools
python -m src.prd_comment_miner --tool score_ship_readiness --args '{"comments":[{"section":"Auth","author":"Alice","text":"Blocker: missing MFA fallback.","age_days":7}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "classify_review_comments",
    {
        "comments": [
            {"id": "C1", "section": "API", "text": "Blocker: pagination limit missing."},
            {"id": "C2", "section": "UI", "text": "Looks good, resolved!", "status": "resolved"},
        ]
    },
)
print(out["result"]["counts"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
