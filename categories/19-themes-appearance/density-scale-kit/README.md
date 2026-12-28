# UI Compact/Cozy/Spacious Density Token Kit (`superai-density-scale-kit`)

Pure Python 3.12 stdlib generator and target-size auditor for multi-density UI token systems.

纯 Python 3.12 标准库实现的多密度界面令牌体系（紧凑/舒适/宽松/触控）与热区合规审计工具。

## Density Modes / 密度模式

- `compact` — Dense tables, developer consoles, and power-user tools.
- `cozy` — Balanced default for web apps and SaaS dashboards.
- `spacious` — Calm, airy layouts for reading and onboarding flows.
- `touch` — Mobile/tablet ergonomics ensuring ≥44px interactive hit targets.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `build_density_profile` | Generate harmonized control heights, padding, spacing, font, icon, and row-height tokens for one mode. |
| `compare_density_modes` | Compare metrics across all or selected density modes side by side. |
| `audit_touch_targets` | Check control heights against WCAG 2.2 Target Size (24px AA / 44px AAA/touch). |
| `export_density_css` | Export `[data-density="..."]` CSS custom properties or DTCG JSON bundle for all 4 modes. |

## CLI Usage / 命令行用法

```bash
python -m src.density_scale_kit --list-tools

python -m src.density_scale_kit --tool build_density_profile --args '{"mode": "compact"}'

python -m src.density_scale_kit --tool export_density_css --args '{"format": "css", "prefix": "ui"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
