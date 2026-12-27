# CVD Colorblindness & Palette Simulator (`superai-colorblind-sim-lab`)

Pure Python 3.12 stdlib color-vision deficiency (CVD) simulator and Delta-E separability auditor.

纯 Python 3.12 标准库实现的色觉障碍模拟与调色板色差可区分度审计工坊。

## Features / 核心功能

- **CVD Simulation / 色觉模拟**: Linear-RGB Viénot matrices for `protanopia`, `deuteranopia`, `tritanopia`, and luminance-weighted `achromatopsia`, with adjustable severity (`0.0`–`1.0`).
- **Perceptual Delta-E / 感知色差**: Exact sRGB ↔ Linear ↔ CIE XYZ (D65) ↔ CIE Lab conversions and CIE76 Delta-E distance.
- **Pairwise Separability Audit / 两两可区分度审计**: Flags color pairs that collapse under any CVD simulation.
- **Remediation & Safe Presets / 修复建议与安全预设**: Suggests adjusted colors to widen minimum CVD Delta-E and ships an Okabe-Ito-inspired categorical palette.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `simulate_color` | Simulate a single hex color across one or all CVD types at configurable severity. |
| `audit_palette_cvd` | Evaluate pairwise Delta-E separability across a palette under normal vision and all CVD simulations. |
| `suggest_cvd_fixes` | Propose adjusted hex colors for colliding palette entries to raise minimum Delta-E across CVD modes. |
| `safe_palette_presets` | Return verified CVD-safe categorical color palettes (`okabe_ito`, `cool_warm_high_contrast`). |

## CLI Usage / 命令行用法

```bash
python -m src.colorblind_sim_lab --list-tools

python -m src.colorblind_sim_lab --tool simulate_color --args '{"hex": "#e11d48", "severity": 1.0}'

python -m src.colorblind_sim_lab --tool audit_palette_cvd --args '{"colors": ["#ef4444", "#22c55e", "#3b82f6"], "min_delta_e": 12.0}'

python -m src.colorblind_sim_lab --tool safe_palette_presets --args '{"name": "okabe_ito"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
