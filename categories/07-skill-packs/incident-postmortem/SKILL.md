---
name: incident-postmortem
description: Blameless SRE incident postmortem workflow for parsing timelines, calculating MTTD/MTTA/MTTR metrics, scaffolding 5-Whys root-cause analysis, auditing action items, and generating structured Markdown reports. / 无指责 SRE 事故复盘工作流技能包，涵盖时间线解析、MTTD/MTTA/MTTR 计算、5-Whys 根因分析、改进项审计与规范 Markdown 报告生成。
---

# Incident Postmortem Skill / 事故复盘技能包

Use this skill whenever an engineering or SRE team needs to draft, review, or score a **blameless incident postmortem**.
当研发或 SRE 团队需要编写、审校或评分**无指责事故复盘报告（Blameless Postmortem）**时使用本技能。

## Core Principles / 核心原则

1. **Blameless by Default / 默认无指责**: Focus on systems, guardrails, tooling, and processes—never on individual fault. Replace phrases like `"human error"` or `"forgot to"` with systemic gaps such as missing validation, unclear runbooks, or absent safeguards.
2. **Evidence Over Memory / 事实优先**: Anchor every claim to UTC timestamps, metrics, logs, and milestone events.
3. **Actionable Follow-ups / 改进可落地**: Every action item must carry a clear owner, priority (`P0`-`P3`), ISO due date (`YYYY-MM-DD`), and category (`prevent`, `detect`, `mitigate`, or `process`).
4. **Learning Multiplier / 经验复用**: Highlight what went well alongside gaps so good incident habits are reinforced.

## Recommended Workflow / 推荐工作流

1. **Collect & Parse Timeline (`parse_timeline`)**: Normalize raw logs, chat notes, or timestamps into chronologically ordered events and detect `started`, `detected`, `acknowledged`, `mitigated`, and `resolved` milestones.
2. **Compute SRE Metrics (`compute_metrics`)**: Derive `MTTD`, `MTTA`, `TTM` (time to mitigate), `MTTR`, and total duration. Compare against severity targets (`SEV0`-`SEV3`).
3. **Classify Root Cause & 5-Whys (`scaffold_five_whys`)**: Categorize primary cause (`configuration`, `deployment`, `capacity`, `dependency`, `data`, `observability`, `security`, `process`), scan narrative text for blaming phrases, and build a 5-Whys chain plus contributing factors.
4. **Audit Action Items (`validate_action_items`)**: Verify every follow-up has an owner, valid priority, ISO due date, concrete verb/title, and optional overdue check.
5. **Render & Score Report (`render_postmortem`)**: Score completeness (0-100, Grade `A`-`D`), list missing sections, and emit a clean, shareable Markdown postmortem.

## Quality Rubric / 质量评审清单

- [ ] Incident metadata complete: ID, title, severity (`SEV0`-`SEV3`), date, author, services affected, impact summary.
- [ ] Chronological UTC timeline with explicit start, detection, ack, mitigation, and resolution events.
- [ ] MTTD, MTTA, TTM, and MTTR computed accurately with SLA/SLO breach flag.
- [ ] Root cause classified into a systemic category with 3-5 linked "Why" steps.
- [ ] Zero blaming phrases in summary, root cause, or timeline descriptions.
- [ ] Action items table complete: owner, priority (`P0`-`P3`), due date (`YYYY-MM-DD`), type, and title.
- [ ] At least one `prevent` or `detect` action item for `SEV0`/`SEV1` incidents.
- [ ] "What Went Well" and "Lessons Learned" sections included.

## Severity Targets / 严重级别参考目标

| Severity | MTTD Target | MTTA Target | MTTR Target |
| --- | --- | --- | --- |
| `SEV0` | <= 5 min | <= 5 min | <= 30 min |
| `SEV1` | <= 10 min | <= 10 min | <= 60 min |
| `SEV2` | <= 30 min | <= 30 min | <= 240 min |
| `SEV3` | <= 60 min | <= 120 min | <= 1440 min |

## Example / 示例

```python
from src.incident_postmortem import handle_tool

timeline = """
2026-12-01T10:00:00Z [started] Deploy rolled out faulty rate-limit config
2026-12-01T10:06:00Z [detected] Alert triggered for elevated 5xx ratio
2026-12-01T10:09:00Z [ack] On-call engineer acknowledged page
2026-12-01T10:22:00Z [mitigated] Rolled back config bundle
2026-12-01T10:35:00Z [resolved] Error rate returned to baseline
"""
parsed = handle_tool("parse_timeline", {"text": timeline})
metrics = handle_tool("compute_metrics", {"events": parsed["result"]["events"], "severity": "SEV1"})
```

## Anti-Patterns to Avoid / 应避免的反模式

- Naming individuals as the "root cause" instead of documenting system conditions.
- Listing vague action items such as `"be more careful"` or `"monitor better"`.
- Omitting due dates or owners, causing postmortem items to stall indefinitely.
- Recording local times without timezone offsets (`Z` / `+00:00`).
