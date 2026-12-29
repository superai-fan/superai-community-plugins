---
name: retro-facil-skill
description: Agile sprint retrospective facilitator skill: classify feedback into Start/Stop/Continue or 4Ls, tally dot-votes, lint SMART action items with owners and due dates, and render crisp bilingual retro reports. / 敏捷迭代复盘主持技能包。
---

# Sprint Retro Facilitator Skill / 敏捷复盘主持技能包

Use this skill to facilitate constructive, outcome-focused **sprint retrospectives** and turn discussion notes into verifiable team improvements.
在主持**敏捷迭代回顾（Sprint Retrospective）**、收敛点票主题并将讨论转化为可追踪改进项时使用本技能。

## Supported Formats / 支持的复盘框架

- **Start / Stop / Continue (`ssc`)**: Action-oriented changes to adopt, retire, or preserve.
- **4Ls (`4ls`)**: `liked`, `learned`, `lacked`, and `longed_for`.

## Recommended Workflow / 推荐工作流

1. **Classify Feedback (`classify_feedback`)**: Sort raw sticky notes into `ssc` or `4ls` buckets using tags or keyword cues.
2. **Tally Dot-Votes (`tally_dot_votes`)**: Enforce per-participant vote caps, flag over-voting, detect ties, and order the discussion agenda.
3. **Lint SMART Actions (`lint_smart_actions`)**: Check every follow-up action item carries a clear action title, measurable criterion, `@owner`, priority, and ISO due date (`YYYY-MM-DD`).
4. **Compute Retro Health (`compute_retro_health`)**: Summarize positive vs friction balance and action hygiene score (`A`-`D`).
5. **Render Bilingual Report (`render_retro_report`)**: Emit a crisp EN/ZH Markdown retrospective report.

## Example / 示例

```python
from src.retro_facil_skill import handle_tool

res = handle_tool(
    "classify_feedback",
    {
        "format": "ssc",
        "notes": [
            "[start] Run automated smoke check after merge",
            "[stop] Skipping PR test plan descriptions",
            "[continue] Pairing on tricky migration tasks",
        ],
    },
)
print(res["result"]["counts"])
```
