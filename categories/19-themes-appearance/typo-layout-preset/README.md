# Typo Layout Preset · 排版与字阶预设工坊

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin for building modular typography scales, system-local CJK/Latin font-stack pairings, optical measure/line-height rules, spacing grids, and ready-to-use CSS output with zero external font CDNs.

### Features

- **Modular Type Scale**: supports 8 classic ratios (`minor-second`, `major-second`, `minor-third`, `major-third`, `perfect-fourth`, `augmented-fourth`, `perfect-fifth`, `golden`).
- **System-Local CJK/Latin Font Stacks**: zero external requests; curated fallback chains for `ui-sans`, `editorial`, `reading-serif`, `technical`, and `mono-code`.
- **Measure & Line-Height Optimizer**: adapts reading measure (`ch`) and line-height for `latin`, `cjk`, and `bilingual` text modes.
- **Spacing Grid**: generates consistent 4px or 8px spacing scales and CSS utility variables.

### MCP Tools

- `build_type_scale` — Compute modular typography steps (`xs`..`5xl`) with `px`, `rem`, line-height, and tracking.
- `pair_font_stacks` — Return curated system-local CJK + Latin font-stack pairings and fallback notes.
- `generate_typo_css` — Compile typography scale, measure rules, font stacks, and spacing grid into CSS.

### CLI Usage

```bash
python src/typo_layout_preset.py --list-tools
python src/typo_layout_preset.py --tool generate_typo_css --args '{"ratio":"major-third","script":"bilingual"}'
```

## 中文说明

基于纯 Python 3.12 标准库的排版与布局预设插件，完全离线、零外部字体请求，提供模块化字阶计算、中英文系统字体搭配、行宽行高优化与间距网格导出。

### 核心能力

- **模块化字阶**：内置 8 种经典比例（小二度至黄金分割），输出 `px`/`rem`、光学行高与字距。
- **中英文字体栈**：纯本地系统字体回退链（`ui-sans`、`editorial`、`reading-serif`、`technical`、`mono-code`）。
- **行宽与行高优化**：针对 `latin`、`cjk` 与 `bilingual` 混排模式自动调整最佳行长与行高。

### MCP 工具

- `build_type_scale` — 计算 `xs` 到 `5xl` 完整字阶参数。
- `pair_font_stacks` — 获取中英文混排系统字体栈搭配方案。
- `generate_typo_css` — 生成可直接引用的排版与间距网格 CSS。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
