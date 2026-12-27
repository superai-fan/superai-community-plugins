# Hardcoded Color & Theme-Leak HTML/CSS Linter (`superai-color-token-lint`)

## English

Pure Python 3.12 standard-library MCP plugin for detecting hardcoded colors in CSS and HTML, mapping them to nearest semantic design tokens using perceptual redmean color distance, scoring theme-migration readiness, and rewriting literals to `var(--token)`.

### Tools

- `scan_hardcoded_colors`: Find raw `#hex`, `rgb()`, `rgba()`, `hsl()`, `hsla()`, and CSS named colors outside `:root` token blocks while counting existing `var(--...)` usages.
- `map_colors_to_tokens`: Match raw colors to the nearest token in a provided palette map using perceptual redmean RGB distance.
- `audit_theme_readiness`: Score dark-mode and theme-token adoption readiness, flagging high-risk neutral leaks (`#fff`, `white`, `#000`, `black`).
- `rewrite_colors_to_tokens`: Replace hardcoded colors inside CSS/HTML rules (preserving `:root` definitions) with `var(--token)` when within a maximum distance threshold.

### CLI Usage

```bash
python -m src.color_token_lint --list-tools
python -m src.color_token_lint --tool scan_hardcoded_colors --args '{"source":":root{--bg:#ffffff}.card{background:#fff;color:#1e293b}"}'
python -m src.color_token_lint --tool map_colors_to_tokens --args '{"colors":["#fefefe","#2560e8"],"tokens":{"--bg":"#ffffff","--primary":"#2563eb"}}'
python -m src.color_token_lint --tool audit_theme_readiness --args '{"source":".btn{background:#2563eb;color:white}"}'
python -m src.color_token_lint --tool rewrite_colors_to_tokens --args '{"source":".card{background:#ffffff;color:#0f172a}","tokens":{"--surface":"#ffffff","--ink":"#0f172a"}}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的硬编码颜色与主题泄漏静态审计器，零外部依赖、零网络请求。

### 工具列表

- `scan_hardcoded_colors`：扫描 CSS/HTML（跳过 `:root` 变量定义区）中的硬编码 `#hex`、`rgb()`、`hsl()` 与命名色值，同时统计 `var(--...)` 使用率。
- `map_colors_to_tokens`：基于感知加权 redmean RGB 距离将硬编码色值匹配至最近的设计令牌。
- `audit_theme_readiness`：评估主题化与深色模式就绪度，重点标记 `#fff`、`white`、`#000` 等主题泄漏点。
- `rewrite_colors_to_tokens`：在阈值范围内安全将硬编码颜色替换为 `var(--token)`。

### 命令行用法

```bash
python -m src.color_token_lint --list-tools
python -m src.color_token_lint --tool audit_theme_readiness --args '{"source":".box{background:#ffffff}"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
