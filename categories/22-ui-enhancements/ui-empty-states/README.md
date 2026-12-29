# Zero-Data, First-Run & Search-Miss Matrix (`superai-ui-empty-states`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing empty-state coverage across application screens (`first_run`, `cleared`, `filtered_empty`, `error_empty`), generating bilingual EN/ZH matrices, and rendering zero-CDN HTML5 previews.

### Tools

- `audit_empty_coverage`: Verify every screen defines all 4 empty-state variants with titles, descriptions, and actionable CTAs.
- `compile_empty_matrix`: Generate complete bilingual EN/ZH empty-state copy across a list of screens.
- `export_empty_matrix_md`: Export the generated empty-state matrix as Markdown.
- `render_empty_preview_html`: Render a self-contained zero-CDN HTML5 gallery previewing the empty-state cards with inline SVG icons.

### CLI Usage

```bash
python -m src.ui_empty_states --list-tools
python -m src.ui_empty_states --tool compile_empty_matrix --args '{"screens":[{"name":"Projects","name_zh":"项目"}]}'
python -m src.ui_empty_states --tool audit_empty_coverage --args '{"screens":[{"name":"Projects","states":{"first_run":{"title":"No projects","cta":"Create"}}}]}'
python -m src.ui_empty_states --tool export_empty_matrix_md --args '{"screens":[{"name":"Reports","name_zh":"报表"}]}'
python -m src.ui_empty_states --tool render_empty_preview_html --args '{"screens":[{"name":"Invoices","name_zh":"账单"}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的无数据、首次使用与搜索无结果态矩阵器，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_empty_coverage`：审计各页面是否完整覆盖首次使用、清空态、筛选无结果与错误空态，并校验 CTA 操作按钮。
- `compile_empty_matrix`：一键生成多页面的中英双语空态文案矩阵。
- `export_empty_matrix_md`：导出结构化 Markdown 空态覆盖矩阵。
- `render_empty_preview_html`：生成零 CDN、带内联 SVG 图标的 HTML5 空态卡片预览页。

### 命令行用法

```bash
python -m src.ui_empty_states --list-tools
python -m src.ui_empty_states --tool compile_empty_matrix --args '{"screens":[{"name":"Tasks","name_zh":"任务"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
