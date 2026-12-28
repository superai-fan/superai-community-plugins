# ARIA Landmark & Heading Outline Visualizer (`superai-dialog-focus-map`)

## English

Pure Python 3.12 standard-library MCP plugin that parses HTML via `html.parser` to extract nested ARIA landmark and heading (`h1`–`h6`) accessibility outline trees, flag hierarchy gaps, and export Mermaid flowcharts.

### Tools

- `extract_heading_outline`: Extract ordered `h1`–`h6` headings, build nested tree levels, and flag missing `h1`, multiple `h1`, skipped heading levels, and empty headings.
- `extract_landmark_tree`: Extract nested semantic HTML5 and ARIA landmarks (`banner`, `navigation`, `main`, `complementary`, `contentinfo`, `dialog`, `alertdialog`, `search`) and flag duplicate unlabeled landmarks.
- `audit_page_structure`: Run heading and landmark audits together and produce a 0–100 accessibility structure score.
- `render_outline_mermaid`: Export a `flowchart TD` Mermaid graph visualizing the landmark and heading outline.

### CLI Usage

```bash
python -m src.dialog_focus_map --list-tools
python -m src.dialog_focus_map --tool extract_heading_outline --args '{"html":"<h1>Title</h1><h3>Skipped</h3>"}'
python -m src.dialog_focus_map --tool extract_landmark_tree --args '{"html":"<header></header><nav aria-label=\"Main\"></nav><main><h1>App</h1></main>"}'
python -m src.dialog_focus_map --tool audit_page_structure --args '{"html":"<main><h1>Docs</h1><h2>Start</h2></main>"}'
python -m src.dialog_focus_map --tool render_outline_mermaid --args '{"html":"<main><h1>Docs</h1><h2>API</h2></main>"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的页面地标与标题大纲结构可视化器，零外部依赖、零网络请求。

### 工具列表

- `extract_heading_outline`：提取 `h1`–`h6` 标题大纲，检测缺失 `h1`、多个 `h1`、跳级标题及空标题。
- `extract_landmark_tree`：提取嵌套语义化 HTML5 与 ARIA 地标节点，并识别未命名的重复地标。
- `audit_page_structure`：合并标题与地标审计，输出 0–100 页面结构健康评分。
- `render_outline_mermaid`：导出 `flowchart TD` 格式的 Mermaid 地标/标题关系图。

### 命令行用法

```bash
python -m src.dialog_focus_map --list-tools
python -m src.dialog_focus_map --tool render_outline_mermaid --args '{"html":"<main><h1>首页</h1><h2>模块</h2></main>"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
