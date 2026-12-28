# UI Empty, Error & Loading State Copy Kit (`superai-empty-state-kit`)

## English

Pure Python 3.12 standard-library MCP plugin for producing bilingual EN/ZH UX microcopy across empty, error, and loading UI states, auditing copy tone, and rendering zero-CDN HTML preview cards.

### Tools

- `generate_state_copy`: Generate EN/ZH title, body, primary CTA, secondary CTA, ARIA announcement, and recovery hints for `empty`, `no_results`, `not_found_404`, `offline`, `permission_denied`, `rate_limited`, `retryable_error`, and `loading` states in `friendly`, `concise`, or `professional` tone.
- `build_state_matrix`: Build a complete multi-state bilingual copy bundle and export i18n-ready `flat` or `nested` dictionaries.
- `audit_microcopy_tone`: Lint UI state copy for blaming phrasing, raw technical jargon, ALL-CAPS shouting, title/body length bloat, and missing action CTAs.
- `render_state_cards_html`: Render a self-contained, zero-CDN, accessible HTML5 preview gallery with inline SVG state icons.

### CLI Usage

```bash
python -m src.empty_state_kit --list-tools
python -m src.empty_state_kit --tool generate_state_copy --args '{"state":"rate_limited","resource":"API requests","tone":"concise"}'
python -m src.empty_state_kit --tool build_state_matrix --args '{"resource":"Projects","layout":"flat"}'
python -m src.empty_state_kit --tool audit_microcopy_tone --args '{"title":"FATAL ERROR","body":"You entered an invalid value and caused an unhandled exception."}'
python -m src.empty_state_kit --tool render_state_cards_html --args '{"resource":"Reports","states":["empty","offline","rate_limited"]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的界面空态、报错与加载文案套件，零外部依赖、零 CDN 资源。

### 工具列表

- `generate_state_copy`：按 `friendly`、`concise`、`professional` 三种语气生成空态、无搜索结果、404、离线、无权限、限流、可重试错误及加载状态的中英双语标题、正文、主次操作按钮与 ARIA 播报文案。
- `build_state_matrix`：一键生成多状态双语文案包，并导出可直接接入前端的 `flat` 或 `nested` i18n 字典。
- `audit_microcopy_tone`：检测指责用户、暴露技术堆栈术语、全大写喊叫感、文案过长及缺少恢复操作按钮等 UX 缺陷。
- `render_state_cards_html`：生成零 CDN、自包含、带内联 SVG 图标的 HTML5 状态卡片预览页。

### 命令行用法

```bash
python -m src.empty_state_kit --list-tools
python -m src.empty_state_kit --tool generate_state_copy --args '{"state":"empty","resource":"项目","tone":"friendly"}'
python -m src.empty_state_kit --tool render_state_cards_html --args '{"resource":"文档","states":["empty","not_found_404","retryable_error"]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
