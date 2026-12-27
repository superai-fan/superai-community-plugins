# code-todo-triage — Prioritized Tech-Debt & TODO Backlog Gen / 代码 TODO 技术债分级与排期清单生成器

Pure Python 3.12 stdlib MCP plugin that parses source comments for `TODO`, `FIXME`, `HACK`, `XXX`, and `NOTE` markers, scores tech-debt urgency by tag severity, owner/ticket presence, age, and critical path, and exports prioritized Markdown/JSON backlogs.

纯 Python 3.12 标准库实现的 MCP 插件，从源码注释中抽取 `TODO`/`FIXME`/`HACK`/`XXX`/`NOTE` 待办项，结合标签严重度、负责人/工单引用、滞留天数与关键路径评分排序并生成 Markdown/JSON 技术债排期清单。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `extract_todo_items` | Scan file-content dicts for TODO/FIXME/HACK/XXX/NOTE annotations with owner/ticket parsing | 扫描源码注释中的待办标记并解析负责人与工单号 |
| `triage_todo_backlog` | Score and bucket tech-debt items into P0/P1/P2/P3 priorities | 按严重度、工单与滞留风险评分并分级为 P0–P3 |
| `summarize_debt_by_tag` | Aggregate counts by marker tag, owner, and missing-ticket hygiene ratio | 按标签、负责人统计分布并计算无工单比例 |
| `render_todo_backlog_md` | Render a prioritized Markdown tech-debt backlog grouped by P0–P3 | 生成按优先级分组的 Markdown 技术债清单 |

## CLI Usage / 命令行用法

```bash
python -m src.code_todo_triage --list-tools
python -m src.code_todo_triage --tool triage_todo_backlog --args '{"files":[{"path":"src/auth.py","content":"# FIXME(alice)[PROJ-42]: tighten token expiry check\n"}]}'
```
