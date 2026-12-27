# Multi-Platform Theme Exporter CSS/Swift/XML (`superai-css-token-export`)

Pure Python 3.12 stdlib multi-platform design-token compiler for Web, iOS, and Android.

纯 Python 3.12 标准库实现的跨平台主题令牌多端编译器（CSS / SwiftUI / Android XML / Jetpack Compose）。

## Targets / 支持输出平台

- `css` — `:root` custom properties (`--prefix-color-*`, `--prefix-spacing-*`, `--prefix-type-*`).
- `swiftui` — SwiftUI `Color` and `CGFloat` static extensions.
- `android_xml` — Valid escaped Android `colors.xml` / `dimens.xml` resources.
- `compose` — Kotlin Jetpack Compose `Color(0xFF...)` & `dp` / `sp` object definitions.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `export_theme_targets` | Compile semantic JSON tokens into one or all targets (`css`, `swiftui`, `android_xml`, `compose`). |
| `convert_color_literal` | Convert a hex color into CSS, SwiftUI sRGB floats, Android XML `#FFRRGGBB`, and Compose `0xFFRRGGBB`. |
| `validate_theme_tokens` | Validate semantic token names, hex color formats, and numeric dimension units. |
| `get_sample_theme` | Return a built-in semantic theme specification template ready for multi-platform export. |

## CLI Usage / 命令行用法

```bash
python -m src.css_token_export --list-tools

python -m src.css_token_export --tool convert_color_literal --args '{"hex": "#2563eb"}'

python -m src.css_token_export --tool export_theme_targets --args '{"targets": ["css", "swiftui", "android_xml", "compose"]}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
