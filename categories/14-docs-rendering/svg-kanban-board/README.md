# Sprint Kanban & Milestone Board SVG Engine (`svg-kanban-board`)

**敏捷看板与冲刺泳道纯 SVG 渲染器** — Pure Python 3.12 stdlib engine that validates sprint Kanban boards, highlights WIP-limit overflows and blocked cards, and renders self-contained zero-CDN SVG boards plus Markdown summaries.

## MCP Tools

- `validate_kanban_board`: checks duplicate card IDs, unknown column references, WIP-limit overflows, blocked cards, and milestone readiness.
- `render_kanban_svg`: compiles a board specification into a crisp light/dark pure-SVG board with optional swimlane grouping.
- `render_kanban_markdown`: generates a compact Markdown sprint status board with tables and blocked-item callouts.
- `compute_board_metrics`: returns per-column load, WIP utilization, story points, blocked counts, and throughput summary.

## CLI Usage

```bash
python -m src.svg_kanban_board --list-tools
python -m src.svg_kanban_board --tool compute_board_metrics --args '{"board": {"title": "Sprint 1", "columns": [{"id": "todo", "title": "To Do", "wip_limit": 3}], "cards": [{"id": "T-1", "title": "Init", "column": "todo", "points": 2}]}}'
```

## 中文说明

基于纯 Python 标准库，将 JSON 冲刺看板编译为零外部依赖 SVG 泳道图与 Markdown 汇总，支持 WIP 超限告警、阻塞卡片高亮、暗亮双主题以及速率统计。
