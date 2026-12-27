# Multi-Format Brand Styleguide & Token Pack (`superai-brand-kit-export`)

Pure Python 3.12 stdlib compiler transforming a single brand specification into CSS, SCSS, DTCG JSON, and zero-CDN HTML styleguides.

纯 Python 3.12 标准库实现的多格式品牌视觉规范与设计令牌打包器。

## Features / 核心功能

- **Single Source of Truth / 单一规范源**: Compiles `colors`, `typography`, `radii`, `elevation`, and `spacing` from one JSON spec.
- **4 Export Targets / 四种导出目标**: Generates CSS custom properties (`:root`), SCSS variables (`$prefix-*`), W3C DTCG JSON, and standalone zero-CDN HTML styleguide pages.
- **Spec Validation / 规范完整性校验**: Verifies required sections, hex syntax, and WCAG contrast between `text` and `surface`/`background` colors.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `validate_brand_spec` | Validate a brand specification dict for completeness, hex syntax, and basic WCAG text/background contrast. |
| `export_brand_bundle` | Export CSS, SCSS, DTCG JSON, and zero-CDN HTML styleguide assets in one call. |
| `render_styleguide_html` | Render a standalone zero-CDN HTML brand styleguide showcasing live swatches, type, radii, and elevation cards. |
| `get_default_brand_spec` | Return a ready-to-customize sample brand specification template. |

## CLI Usage / 命令行用法

```bash
python -m src.brand_kit_export --list-tools

python -m src.brand_kit_export --tool export_brand_bundle --args '{"prefix": "brand", "formats": ["css", "scss", "json"]}'

python -m src.brand_kit_export --tool validate_brand_spec --args '{}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
