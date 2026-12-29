# Standup Rollup Generator / 异步站会汇总生成器

Pure-Python 3.12 stdlib async team standup parser, blocker-aging tracker, dependency extractor, and Markdown digest generator.
纯 Python 3.12 标准库异步站会消息解析、阻塞项滞留统计、跨组依赖提取与 Markdown 汇总插件。

- Homepage: <https://superai.fan/plugins/standup-rollup-gen>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Standup Parsing**: Extracts `yesterday`, `today`, and `blockers` per contributor from EN/ZH Slack/chat standup updates (`Yesterday:`/`Today:`/`Blocked:`, `昨日:`/`今日:`/`阻塞:`).
  **双语站会解析**：从文本中按成员提取昨日进展、今日计划与阻塞点。
- **Blocker Aging**: Compares sequential daily blocker snapshots to compute consecutive carry-over days and flag stale blockers (>= 2 days).
  **阻塞滞留天数追踪**：对比多日快照识别连续未解除的顽固阻塞。
- **Cross-Team Dependency Detection**: Spots `@team`/`team:`/`waiting on` dependencies across contributor updates.
  **跨团队依赖识别**：自动标记跨组等待与协同请求。
- **Missing Update Check & Rollup Export**: Highlights missing expected roster members and outputs clean Markdown or JSON rollups.
  **未提交提醒与导出**：对比成员名单输出缺交人员与 Markdown/JSON 汇总报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_standup_updates` | Parse contributor messages into yesterday, today, and blockers sections. |
| `age_carried_blockers` | Track blocker carry-over age across sequential daily standup snapshots. |
| `detect_cross_team_deps` | Extract cross-team dependency mentions (`waiting on`, `@team`, `依赖`). |
| `check_missing_updates` | Compare submitted contributors against expected team roster. |
| `render_standup_rollup` | Render parsed standups, blockers, dependencies, and missing members as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.standup_rollup_gen --list-tools
python -m src.standup_rollup_gen --tool parse_standup_updates --args '{"updates": [{"author": "Alice", "content": "Yesterday: Shipped API\nToday: Write tests\nBlockers: Waiting on @security"}]}'
```

## Python API Example / Python 调用示例

```python
from src.standup_rollup_gen import handle_tool

out = handle_tool(
    "parse_standup_updates",
    {
        "updates": [
            {"author": "Alice", "content": "Yesterday: Finished schema.\nToday: Deploy canary.\nBlockers: None"},
            {"author": "Bob", "content": "昨日：完成接口。\n今日：联调测试。\n阻塞：等待 @infra 审批。"},
        ],
    },
)
print(out["ok"], out["result"]["summary"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
