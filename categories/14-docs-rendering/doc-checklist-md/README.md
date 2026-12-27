# Interactive Markdown Task-List Rollup QA (`doc-checklist-md`)

**Markdown 任务清单进度统计与阻塞追踪器** — Pure Python 3.12 stdlib task-list parser scanning `- [x]`/`- [ ]` items (with optional `@owner`, `due:YYYY-MM-DD`, `[BLOCKED]`, and `[P0]` markers) across multi-section docs to produce completion KPIs, owner rollups, and release-readiness digests.

## MCP Tools

- `parse_task_checklists`: extracts tasks (skipping fenced code blocks) with checked state, section, owner, due date, priority, and blocked flag.
- `compute_checklist_rollup`: returns global and per-section completion %, overdue counts, blocked items, and per-owner task breakdown.
- `render_progress_markdown`: outputs a formatted Markdown status summary with ASCII progress bars, owner table, and blocker digest.
- `extract_action_digest`: filters open overdue or blocked tasks sorted by priority for quick stand-up/handoff notes.

## CLI Usage

```bash
python -m src.doc_checklist_md --list-tools
python -m src.doc_checklist_md --tool compute_checklist_rollup --args '{"markdown": "# Launch\n- [x] Docs @alice\n- [ ] Smoke test @bob due:2026-12-20"}'
```

## 中文说明

纯 Python 标准库 Markdown 任务清单统计器，自动汇总章节完成率、逾期任务、阻塞项和负责人待办，并输出带进度条的 Markdown 汇总报告。
