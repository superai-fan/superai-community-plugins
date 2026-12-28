# EyeCare Warm Theme · 护眼暖纸低蓝光主题

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

A pure-Python 3.12 stdlib MCP plugin for generating warm-paper, low-blue-light reading themes with blue-light attenuation scoring and sepia/amber tonal scales.

### Features

- **Reading Presets**: `dawn-paper`, `parchment`, `amber-desk`, and `candle-night`.
- **Blue-Light Attenuation Score**: estimates blue-channel emission reduction relative to pure `#FFFFFF`.
- **Warmth & Dimming Control**: smoothly tune warmth level (`0.0..1.0`) and dimming factor (`0.0..0.35`).
- **Amber/Sepia Ramp**: interpolated 5–11 step tonal scale with WCAG contrast against canvas.

### MCP Tools

- `generate_eyecare_theme` — Generate warm-paper tokens, CSS variables, blue-light attenuation, and contrast metrics.
- `build_amber_ramp` — Build an interpolated amber/sepia tonal ramp with step contrast ratios.
- `compare_reading_presets` — Compare and rank reading presets by blue-light attenuation, glare, and contrast.

### CLI Usage

```bash
python src/eyecare_warm_theme.py --list-tools
python src/eyecare_warm_theme.py --tool generate_eyecare_theme --args '{"preset":"parchment","warmth":0.6}'
```

## 中文说明

基于纯 Python 3.12 标准库的护眼暖纸低蓝光主题插件，离线生成低蓝光阅读配色、蓝光衰减评分与琥珀/羊皮纸色阶。

### 核心能力

- **阅读预设**：`dawn-paper`（晨纸）、`parchment`（羊皮纸）、`amber-desk`（暖灯书桌）、`candle-night`（夜读烛光）。
- **蓝光衰减评分**：相对于标准纯白 `#FFFFFF` 计算蓝光通道能量下降比例与舒适度指标。
- **色阶与对比度**：生成 5–11 阶琥珀/棕褐色阶，并校验正文对纸面背景的 WCAG 对比度。

### MCP 工具

- `generate_eyecare_theme` — 生成护眼主题令牌、CSS 变量与蓝光衰减指标。
- `build_amber_ramp` — 生成可配置阶数的琥珀/棕褐色阶与对比度表。
- `compare_reading_presets` — 对比所有内置护眼预设的衰减率、眩光指数与阅读对比度。

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
