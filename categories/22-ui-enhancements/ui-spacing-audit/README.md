# CSS Spacing-Scale & Off-Grid Pixel Linter (`superai-ui-spacing-audit`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing CSS `margin`, `padding`, and `gap` declarations against 4px/8px spacing scales, surfacing off-grid pixel drift, generating histograms, and snapping declarations to semantic spacing tokens.

### Tools

- `scan_css_spacing`: Inspect `margin*`, `padding*`, and `*gap` declarations (including multi-value shorthands) and flag off-grid `px`/`rem` literals.
- `suggest_spacing_tokens`: Generate a `:root { --space-* }` scale and map off-grid values to their closest snapped token.
- `rewrite_css_spacing`: Rewrite spacing declarations to snapped `px` or `var(--space-*)` references.
- `compute_spacing_histogram`: Count occurrences of every spacing value across a stylesheet and flag near-duplicate sprawl.

### CLI Usage

```bash
python -m src.ui_spacing_audit --list-tools
python -m src.ui_spacing_audit --tool scan_css_spacing --args '{"css":".card{padding:13px 16px;gap:10px}","base_px":8}'
python -m src.ui_spacing_audit --tool suggest_spacing_tokens --args '{"css":".box{margin:14px;padding:24px}","base_px":4}'
python -m src.ui_spacing_audit --tool rewrite_css_spacing --args '{"css":".box{padding:13px 18px}","base_px":4,"use_vars":true}'
python -m src.ui_spacing_audit --tool compute_spacing_histogram --args '{"css":".a{gap:8px}.b{gap:10px}.c{padding:8px}"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的 CSS 间距尺度与非栅格像素值审计器，零外部依赖、零网络请求。

### 工具列表

- `scan_css_spacing`：扫描 `margin*`、`padding*`、`*gap`（含简写多值）中的 `px`/`rem` 字面量并标记偏离栅格的取值。
- `suggest_spacing_tokens`：生成 `:root { --space-* }` 变量阶梯并为所有非栅格值推荐最近吸附令牌。
- `rewrite_css_spacing`：确定性地将间距声明吸附改写为规整像素或 `var(--space-*)` 变量。
- `compute_spacing_histogram`：统计样式表中所有间距值的出现频次并识别相近冗余值。

### 命令行用法

```bash
python -m src.ui_spacing_audit --list-tools
python -m src.ui_spacing_audit --tool scan_css_spacing --args '{"css":".card{padding:15px}","base_px":4}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
