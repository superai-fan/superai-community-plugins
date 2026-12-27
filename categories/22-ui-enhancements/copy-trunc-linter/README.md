# UI Label Truncation, Ellipsis & Wrapping QA (`superai-copy-trunc-linter`)

## English

Pure Python 3.12 standard-library MCP plugin for estimating rendered pixel widths across Latin and CJK scripts, auditing UI label truncation and line-clamp overflow, suggesting concise rewrites, and emitting clean ellipsis CSS rules.

### Tools

- `estimate_text_width`: Compute script-aware rendered pixel width for EN/CJK/fullwidth strings given `font_size_px`, `bold`, and `letter_spacing_px`.
- `audit_label_truncation`: Check a list of UI labels (`button`, `tab`, `nav`, `badge`, `card_title`) against `max_width_px` and `max_lines` budgets.
- `suggest_concise_rewrite`: Remove verbose filler phrases (`Please`, `Click here to`, `请点击`) and propose shorter button/nav labels within budget.
- `generate_ellipsis_css`: Generate single-line ellipsis or multi-line `line-clamp` CSS rules including flex-item `min-width: 0` safety.

### CLI Usage

```bash
python -m src.copy_trunc_linter --list-tools
python -m src.copy_trunc_linter --tool estimate_text_width --args '{"text":"保存并继续 Save","font_size_px":14}'
python -m src.copy_trunc_linter --tool audit_label_truncation --args '{"labels":[{"id":"btn1","text":"Click here to save your preferences","max_width_px":120,"role":"button"}]}'
python -m src.copy_trunc_linter --tool suggest_concise_rewrite --args '{"text":"Please click here to delete configuration","max_width_px":120}'
python -m src.copy_trunc_linter --tool generate_ellipsis_css --args '{"class_name":"nav-label","max_lines":1}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的界面文案截断省略与换行溢出质检器，零外部依赖、零网络请求。

### 工具列表

- `estimate_text_width`：综合拉丁比例字体、CJK 全角字符及加粗/字间距参数估算真实渲染像素宽度。
- `audit_label_truncation`：对比按钮、标签页、导航项等控件预算，检测单行截断省略与多行溢出风险。
- `suggest_concise_rewrite`：自动剔除冗余语气词与填充词并应用常用缩写，生成精简改写建议。
- `generate_ellipsis_css`：导出包含 `min-width: 0` 防撑爆保护的单行省略或多行 `line-clamp` CSS 样式。

### 命令行用法

```bash
python -m src.copy_trunc_linter --list-tools
python -m src.copy_trunc_linter --tool estimate_text_width --args '{"text":"立即保存配置","font_size_px":14,"bold":true}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
