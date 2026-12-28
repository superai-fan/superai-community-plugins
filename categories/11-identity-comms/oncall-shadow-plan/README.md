# On-Call Shadow Planner / 值班跟岗排班与晋级规划器

Offline on-call shadowing and onboarding schedule builder written in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线值班跟岗排班与新人晋级评估工具，零网络调用。

## Features / 核心特性

- **Balanced shadow pairing / 均衡跟岗配对**: Pairs trainees with primary responders honoring timezone compatibility, max shadow caps, and mentor diversity.
- **Workload cap auditing / 负荷上限审计**: Flags mentors or trainees exceeding shift caps or running consecutive shadow weeks without rest.
- **Milestone coverage checks / 里程碑覆盖校验**: Validates required ramp stages such as alert triage, handoff notes, postmortem drafting, and reverse shadowing.
- **Graduation rubric evaluation / 晋级标准评估**: Scores each trainee against configurable thresholds and lists remaining blockers.
- **Markdown onboarding export / 上手计划导出**: Renders clean team-ready onboarding tables.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_shadow_schedule` | Pair trainees with primary shifts respecting caps and timezone offsets. | 按负荷上限与时区匹配生成跟岗配对排班。 |
| `audit_shadow_workload` | Check mentor and trainee shift counts, gaps, and mentor diversity. | 审计导师与新人排班量、连续周次与导师多样性。 |
| `check_milestone_coverage` | Verify required onboarding milestones against completed trainee items. | 校验新人阶段里程碑覆盖率与缺口项。 |
| `evaluate_graduation_readiness` | Score trainees against graduation rubric criteria and blockers. | 按晋级评分细则评估是否可独立值班。 |
| `render_onboarding_markdown` | Export the shadow schedule and readiness status as Markdown. | 导出 Markdown 格式跟岗排班与晋级报告。 |

## CLI Usage / 命令行用法

```text
python src/oncall_shadow_plan.py --list-tools
python src/oncall_shadow_plan.py --tool build_shadow_schedule --args '{"primary_shifts":[{"week":1,"primary":"alice","tz_offset":0}],"trainees":[{"name":"sam","tz_offset":1}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "build_shadow_schedule",
    {
        "primary_shifts": [{"week": 1, "primary": "alice", "tz_offset": 0}],
        "trainees": [{"name": "sam", "tz_offset": 1}],
    },
)
print(result["ok"], len(result["result"]["assignments"]))
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
