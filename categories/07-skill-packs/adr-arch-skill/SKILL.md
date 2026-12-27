---
name: adr-arch-skill
description: Architecture Decision Record (ADR) workflow skill for creating MADR and Nygard ADRs, enforcing status lifecycle transitions, validating required sections and trade-off matrices, auditing supersession graphs, and rendering index tables with changelogs. / 架构决策记录（ADR）技能包，支持 MADR/Nygard 模板创建、状态流转、章节与权衡矩阵校验、替代关系图审计以及索引与变更日志生成。
---

# Architecture Decision Record Skill / 架构决策记录技能包

Use this skill when documenting, reviewing, migrating, or auditing architectural decisions in **MADR** or **Nygard** ADR format.
当需要编写、评审、演进或审计 **MADR** / **Nygard** 格式的架构决策记录（ADR）时使用本技能。

## Status Lifecycle / 状态生命周期

```text
proposed -> accepted | rejected | deprecated
accepted -> deprecated | superseded
deprecated -> superseded
rejected / superseded -> terminal (new decision requires a new ADR)
```

- **Never overwrite history / 不篡改历史**: When an accepted decision changes, create a new ADR with `supersedes: [ADR-XXXX]` and transition the old ADR to `superseded` with `superseded_by: ADR-YYYY`.

## Recommended Workflow / 推荐工作流

1. **Draft ADR (`create_adr`)**: Assign the next sequential ID (`ADR-0001`, `ADR-0002`, ...), pick `madr` (default, includes drivers and trade-off matrix) or `nygard` (concise context/decision/consequences).
2. **Validate Structure (`validate_adr`)**: Confirm required headings, valid status, ISO date, heading/ID consistency, and a non-empty trade-off matrix comparing at least two options.
3. **Transition Lifecycle (`transition_status`)**: Safely move status forward (e.g., `proposed` -> `accepted`, or `accepted` -> `superseded`), updating `superseded_by` and appending a changelog line.
4. **Audit Supersession Graph (`analyze_graph`)**: Detect broken references, asymmetric `supersedes`/`superseded_by` pairs, cycles, duplicate IDs, and orphan superseded records.
5. **Publish Index (`render_index`)**: Emit a clean Markdown ADR index table, status counts, active decision list, and chronological changelog.

## ADR Review Checklist / 评审清单

- [ ] Sequential ID (`ADR-XXXX`) matches filename and title heading.
- [ ] Status is one of `proposed`, `accepted`, `deprecated`, `superseded`, or `rejected`.
- [ ] Date uses ISO format (`YYYY-MM-DD`).
- [ ] Context explains constraints and forces clearly without prescribing the solution prematurely.
- [ ] MADR documents include at least 2 decision drivers and a trade-off matrix with >= 2 options.
- [ ] Consequences explicitly list both positive outcomes and negative trade-offs / risks.
- [ ] Supersession links are symmetric across both old and new ADR files.

## Example / 示例

```python
from src.adr_arch_skill import handle_tool

created = handle_tool(
    "create_adr",
    {
        "title": "Adopt SQLite WAL mode for local indexing",
        "existing_ids": ["ADR-0001"],
        "template": "madr",
        "context": "Concurrent reads stall during background index updates.",
        "decision": "Enable WAL journal mode with synchronous=NORMAL.",
        "drivers": ["Read latency", "Crash safety", "Zero external daemon"],
        "options": [
            {"name": "SQLite WAL", "scores": {"Read latency": "High", "Crash safety": "High", "Ops cost": "Low"}},
            {"name": "Rollback journal", "scores": {"Read latency": "Low", "Crash safety": "High", "Ops cost": "Low"}},
        ],
    },
)
```

## Anti-Patterns to Avoid / 应避免的反模式

- Editing an `accepted` ADR to reverse its conclusion instead of superseding it with a new record.
- Listing only one option with no trade-offs or negative consequences.
- Leaving broken `supersedes` pointers after renaming or deleting ADR files.
