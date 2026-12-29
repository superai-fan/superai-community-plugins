# Semantic Status Pill, Tag & Stepper SVG Kit (`superai-state-badge-kit`)

## English

Pure Python 3.12 standard-library MCP plugin for generating accessible, zero-CDN HTML and inline SVG status badges, KPI delta pills, and progress steppers with built-in WCAG 2.1 contrast verification.

### Tools

- `render_status_badge`: Emit semantic HTML and standalone SVG pills for `success`, `warning`, `error`, `info`, `pending`, and `neutral` states with non-color icon indicators and verified WCAG contrast ratios.
- `render_kpi_delta_pill`: Compute percentage delta and trend polarity (`higher_is_better` / `lower_is_better`) and render an accessible HTML/SVG KPI delta pill.
- `render_progress_stepper`: Render accessible horizontal progress steppers in HTML (`<ol>` with `aria-current="step"`) or inline SVG.
- `verify_badge_contrast`: Check WCAG 2.1 luminance contrast ratios for foreground/background hex color pairs and recommend accessible foreground alternatives.

### CLI Usage

```bash
python -m src.state_badge_kit --list-tools
python -m src.state_badge_kit --tool render_status_badge --args '{"label":"Healthy","tone":"success","variant":"soft"}'
python -m src.state_badge_kit --tool render_kpi_delta_pill --args '{"current":180,"previous":240,"label":"Latency","polarity":"lower_is_better"}'
python -m src.state_badge_kit --tool render_progress_stepper --args '{"steps":["Draft","Review","Approved","Live"],"current_index":2,"format":"svg"}'
python -m src.state_badge_kit --tool verify_badge_contrast --args '{"fg":"#64748b","bg":"#f1f5f9"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的语义状态徽章与步骤条组件套件，零外部依赖、零 CDN 资源。

### 工具列表

- `render_status_badge`：生成 `success`、`warning`、`error`、`info`、`pending`、`neutral` 语义状态徽章的 HTML 与独立 SVG，内置图标防纯颜色依赖并校验对比度。
- `render_kpi_delta_pill`：按指标极性（越高越好 / 越低越好）计算涨跌幅与语义色，输出无障碍 KPI 变化标签。
- `render_progress_stepper`：生成包含 `aria-current="step"` 的语义化 HTML 或内联 SVG 横向步骤条。
- `verify_badge_contrast`：校验自定义前背景色配对的 WCAG 2.1 对比度并推荐安全替代前景色。

### 命令行用法

```bash
python -m src.state_badge_kit --list-tools
python -m src.state_badge_kit --tool render_status_badge --args '{"label":"运行中","tone":"success"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
