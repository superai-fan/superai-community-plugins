# Design Doc Open-Questions & Signoff Log (`spec-open-qs-log`)

**技术方案待决问题与签审台账引擎** — Pure Python 3.12 stdlib engine extracting `[OPEN]`, `[TBD]`, `[TODO]`, and `[DECISION]` items from RFC/design drafts with inline priority (`P0`/`P1`/`P2`), `@owner`, and `due:YYYY-MM-DD` metadata, enforcing signoff readiness gates.

## MCP Tools

- `extract_open_items`: scans Markdown drafts (skipping fenced code blocks) for tagged open questions, TBDs, and recorded decisions.
- `check_signoff_gate`: determines whether a design doc is ready for signoff by checking unresolved P0 blockers, unowned items, and overdue deadlines.
- `render_status_table`: compiles extracted items into a grouped Markdown decision & open-questions tracker table.
- `summarize_by_owner`: aggregates open vs decided counts and overdue items per owner.

## CLI Usage

```bash
python -m src.spec_open_qs_log --list-tools
python -m src.spec_open_qs_log --tool check_signoff_gate --args '{"markdown": "# RFC\n- [OPEN][P0] Cache TTL? @alice due:2026-12-30"}'
```

## 中文说明

纯 Python 标准库技术方案待决问题台账引擎，自动提取 RFC 草稿中的 `[OPEN]`/`[TBD]`/`[DECISION]` 标签、优先级、负责人与截止日期，并在签审前拦截未决 P0 阻断项。
