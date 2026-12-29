# Actionable UI Error-State & Recovery Matrix (`superai-ux-error-catalog`)

## English

Pure Python 3.12 standard-library MCP plugin for managing and auditing bilingual EN/ZH UI error-state catalogs with actionable recovery guidance, non-blaming tone checks, support-ref coverage, and Markdown / zero-CDN HTML exports.

### Tools

- `audit_error_catalog`: Audit error entries for duplicate codes, missing EN/ZH copy, blaming phrasing, raw jargon, missing recovery actions, and missing support references on critical errors.
- `resolve_error_state`: Look up an error entry by code with safe generic fallback and return ARIA-ready localized banner copy.
- `export_error_matrix_md`: Export the error catalog as a clean bilingual Markdown matrix table.
- `render_error_catalog_html`: Render a self-contained zero-CDN accessible HTML5 error reference guide.

### CLI Usage

```bash
python -m src.ux_error_catalog --list-tools
python -m src.ux_error_catalog --tool audit_error_catalog --args '{"entries":[{"code":"ERR_AUTH","title_en":"Session expired","cause_en":"Your sign-in timed out.","action_en":"Sign in again","title_zh":"登录已过期","cause_zh":"会话超时。","action_zh":"重新登录","severity":"warning"}]}'
python -m src.ux_error_catalog --tool resolve_error_state --args '{"code":"ERR_TIMEOUT","locale":"zh"}'
python -m src.ux_error_catalog --tool export_error_matrix_md --args '{"title":"App Error Matrix"}'
python -m src.ux_error_catalog --tool render_error_catalog_html --args '{"title":"Error Guide"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的界面错误态与恢复引导文案矩阵器，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_error_catalog`：审计错误码唯一性、中英双语完整性、指责用户语气、底层术语暴露、恢复操作与高危支持编号缺失。
- `resolve_error_state`：按错误码查询对应双语文案与 ARIA 播报属性，未知错误码自动回退到通用友好提示。
- `export_error_matrix_md`：导出结构化双语 Markdown 错误矩阵表格。
- `render_error_catalog_html`：渲染零 CDN、自包含的无障碍 HTML5 错误指南页面。

### 命令行用法

```bash
python -m src.ux_error_catalog --list-tools
python -m src.ux_error_catalog --tool resolve_error_state --args '{"code":"ERR_RATE_LIMIT","locale":"zh"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
