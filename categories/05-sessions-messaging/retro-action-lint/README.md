# Retro Action Lint / 复盘行动项SMART校验

Pure Python 3.12 stdlib SMART validator for agile retrospective and postmortem action items. Audits specificity, measurability, single ownership, due dates, verification links, systemic-vs-manual balance, and overlapping duplicate tasks.

纯 Python 3.12 标准库实现的敏捷复盘与事故复盘行动项校验插件。按 SMART 原则审计具体性、可衡量指标、单一负责人、截止日期、验证链接，检测系统性改进比例与重复任务。

## Features / 功能特性

- **SMART Item Linting / 单项 SMART 校验**: Scores specificity, measurability, single owner, verification link, and deadline.
- **Batch Summary / 批量汇总评估**: Calculates dimension pass rates, grade, and top remediation gaps.
- **Overlap Deduplication / 重复任务聚类**: Groups near-duplicate actions via token & trigram similarity and keeps the strongest wording.
- **Postmortem Balance / 系统性改进占比**: Flags vague blame/reminder phrases and owner workload concentration.
- **Report Rendering / 报告生成**: Outputs Markdown checklists or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `lint_action_item` | Validate one action item against SMART criteria / 校验单条行动项 SMART 得分 |
| `lint_action_batch` | Lint a batch of retro action items / 批量校验复盘行动项 |
| `dedupe_action_items` | Detect overlapping tasks and select canonical wording / 去重合并相似任务 |
| `check_postmortem_balance` | Audit systemic vs reminder ratio and owner load / 审计系统性改进占比与负载 |
| `render_retro_lint_report` | Output Markdown or JSON retro lint report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.retro_action_lint --list-tools
python -m src.retro_action_lint --tool lint_action_item --args '{"item":{"text":"Add p95 < 200ms alert rule for checkout API","owner":"Alice","due":"2026-12-31","verify_ref":"PR-412"}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "lint_action_item",
    {"item": {"text": "Be more careful during deploys", "owner": "team"}},
)
print(out["result"]["score"], out["result"]["issues"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
