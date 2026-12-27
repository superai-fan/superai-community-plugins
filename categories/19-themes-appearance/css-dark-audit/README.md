# Dark-Mode Hardcoded-White & Contrast QA (`css-dark-audit`)

深色模式硬编码白底与对比度审计器 — Pure Python 3.12 stdlib MCP plugin that parses CSS dark-mode blocks (`[data-theme="dark"]`, `.dark`, `@media (prefers-color-scheme: dark)`), detects pure-white / pure-black traps, missing `color-scheme` declarations, and low-contrast text or border pairs, and generates deterministic remediation CSS.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_dark_css` | Scan dark-mode CSS blocks for traps, missing `color-scheme`, and contrast failures / 全面审计深色模式 CSS 并输出问题清单与健康评分 |
| `extract_dark_blocks` | Extract dark-mode selectors, media scopes, and parsed declarations / 提取深色模式选择器、媒体查询上下文与声明明细 |
| `check_contrast_pair` | Compute WCAG 2.1 contrast ratio for text and UI border pairs / 计算前景色或边框与背景的 WCAG 2.1 对比度 |
| `suggest_dark_fixes` | Emit patched dark-mode CSS replacing pure-white/black traps / 生成替换纯白纯黑并补齐 `color-scheme` 的修复 CSS |

## CLI Usage / 命令行用法

```bash
python -m src.css_dark_audit --list-tools
python -m src.css_dark_audit --tool check_contrast_pair --args '{"foreground": "#e2e8f0", "background": "#0f172a"}'
python -m src.css_dark_audit --tool audit_dark_css --args '{"css": ".dark { background: #fff; color: #111; }"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
