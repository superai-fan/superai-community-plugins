# RFC Debate Tally / RFC评审立场与共识统计

Pure Python 3.12 stdlib consensus analyzer for RFC and ADR review threads. Maps latest stakeholder stances (`support`, `neutral`, `oppose`, `concern`), tracks unresolved objections, checks required quorum, and computes approval verdicts.

纯 Python 3.12 标准库实现的 RFC/ADR 评审立场与共识统计插件。解析各利益相关方最新表态（支持/中立/反对/顾虑），追踪未解决异议，校验法定投票人数并输出裁决结论。

## Features / 功能特性

- **Stance Mapping / 立场解析与去重**: Parses `+1`, `0`, `-1`, `LGTM`, `concern`, `block`, `支持`, `反对`, `顾虑`, keeping each stakeholder's latest stance.
- **Unresolved Objection Tracker / 未决异议追踪**: Separates open objections/concerns from resolved threads so nothing slips past sign-off.
- **Quorum & Required Reviewers / 法定人数与必审校验**: Checks participation count against `quorum_min` and mandatory approver lists.
- **Consensus Verdict / 共识裁决**: Emits `approved`, `approved_with_concerns`, `blocked`, or `no_quorum`.
- **Report Rendering / 报告渲染**: Outputs Markdown tally tables or JSON summaries.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `map_stakeholder_stances` | Extract latest stance per reviewer from comments / 解析各评审人最新立场 |
| `extract_unresolved_objections` | List open objections and blocking concerns / 列出未决异议与顾虑 |
| `evaluate_quorum_verdict` | Compute quorum pass, approvals, and verdict / 评估法定人数与裁决结论 |
| `tally_rfc_thread` | Run full stance, objection, and quorum analysis / 执行完整 RFC 共识统计 |
| `render_rfc_tally_report` | Render Markdown or JSON consensus report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.rfc_debate_tally --list-tools
python -m src.rfc_debate_tally --tool evaluate_quorum_verdict --args '{"comments":[{"author":"Alice","text":"+1 LGTM"},{"author":"Bob","text":"+1 support"},{"author":"Carol","text":"0 neutral"}],"quorum_min":3}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "evaluate_quorum_verdict",
    {
        "comments": [
            {"author": "Alice", "text": "+1 approved"},
            {"author": "Bob", "text": "-1 block: missing migration rollback"},
        ],
        "quorum_min": 2,
    },
)
print(out["result"]["verdict"], out["result"]["unresolved_objections"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
