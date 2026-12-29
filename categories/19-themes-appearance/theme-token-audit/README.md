# Theme Token Audit · 设计令牌与对比度审计

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin that audits JSON and CSS design-token packs for WCAG AA/AAA contrast compliance, duplicate or unused tokens, hardcoded CSS colors, and generates hue-preserving accessibility fixes.

### Features

- **JSON & CSS Parsing**: accepts flat/nested JSON token dictionaries (including `$value` entries) and CSS custom property blocks (`--token: #hex;`).
- **WCAG Contrast Audit**: checks explicit foreground/background pairs against `AA` (4.5:1), `AA-Large` (3.0:1), or `AAA` (7.0:1).
- **Hygiene Checks**: flags duplicate hex values, unused tokens not referenced via `var(--token)`, invalid hex values, and hardcoded hex literals in CSS rules.
- **Accessible Fix Suggestions**: binary-searches HSL lightness to propose the nearest passing hex color while preserving hue and saturation.

### MCP Tools

- `audit_contrast_pairs` — Audit contrast pairs against AA/AAA targets and attach fix suggestions to failures.
- `audit_token_hygiene` — Detect duplicates, unused tokens, invalid hex entries, and hardcoded CSS color literals.
- `suggest_accessible_fix` — Compute the closest WCAG-compliant foreground color for a given background.

### CLI Usage

```bash
python src/theme_token_audit.py --list-tools
python src/theme_token_audit.py --tool suggest_accessible_fix --args '{"fg":"#999999","bg":"#FFFFFF","level":"AA"}'
```

## 中文说明

基于纯 Python 3.12 标准库的设计令牌与无障碍审计插件，支持解析 JSON/CSS 令牌、检测 WCAG AA/AAA 对比度问题、发现重复/未引用/硬编码色值，并自动生成修复色值建议。

### 核心能力

- **JSON/CSS 令牌解析**：支持嵌套 `$value` JSON 令牌与 CSS 自定义属性声明。
- **对比度校验**：按 `AA`（4.5:1）、`AA-Large`（3.0:1）、`AAA`（7.0:1）标准评估前景色/背景色组合。
- **令牌卫生检查**：识别重复色值、未通过 `var(--*)` 引用的令牌以及 CSS 规则中的硬编码色值。
- **无障碍修复**：在保持原色相与饱和度的前提下搜索最接近的合规色值。

### MCP 工具

- `audit_contrast_pairs` — 批量校验前景色/背景色对比度并给出修复建议。
- `audit_token_hygiene` — 扫描重复、未引用、无效与硬编码颜色。
- `suggest_accessible_fix` — 计算指定前景色/背景色组合的最近合规替换色。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
