# Midnight OLED Theme · 午夜真黑 OLED 主题

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin generating true-black OLED deep-night themes with zero-glare surface elevation ladders, phosphor accent variants, and dark-pixel power-saving estimates.

### Features

- **Surface Elevation Ladder**: pure `#000000` canvas progressing through controlled near-black elevation steps (`neutral`, `obsidian`, `slate-tint`).
- **Phosphor Accents**: `emerald`, `amber`, `cyan`, `violet`, and `ice`, each verified against `#000000` and elevated surfaces.
- **OLED Power Estimator**: computes weighted dark-pixel ratio and estimated OLED power savings percentage relative to a standard light UI.

### MCP Tools

- `generate_oled_theme` — Generate true-black OLED tokens, CSS custom properties, and elevation ladder.
- `estimate_oled_power` — Estimate dark-pixel ratio and relative OLED power savings percentage.
- `list_phosphor_variants` — Compare all phosphor accents with WCAG contrast ratios on canvas and elevated cards.

### CLI Usage

```bash
python src/midnight_oled_theme.py --list-tools
python src/midnight_oled_theme.py --tool generate_oled_theme --args '{"accent":"emerald","tint":"neutral"}'
```

## 中文说明

基于纯 Python 3.12 标准库的午夜真黑 OLED 主题插件，离线生成零眩光真黑层级配色、荧光强调色及 OLED 省电估算报告。

### 核心能力

- **零眩光层级灰阶**：以 `#000000` 为基底，提供 `neutral`、`obsidian`、`slate-tint` 三套微色调海拔阶梯。
- **荧光强调色**：内置 `emerald`（翠绿）、`amber`（琥珀）、`cyan`（青蓝）、`violet`（紫罗兰）、`ice`（冰蓝）。
- **省电估算**：基于加权像素亮度估算暗像素占比及相对浅色界面的 OLED 能耗节省比例。

### MCP 工具

- `generate_oled_theme` — 生成 OLED 真黑令牌与 CSS 变量。
- `estimate_oled_power` — 计算暗像素比例与相对能耗节省估算。
- `list_phosphor_variants` — 对比所有荧光强调色在不同暗色层级上的对比度。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
