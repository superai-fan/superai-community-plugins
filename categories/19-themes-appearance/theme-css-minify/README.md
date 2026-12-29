# Zero-Dep CSS Theme Minifier & Dead-Rule Pruner (`superai-theme-css-minify`)

Pure Python 3.12 stdlib CSS minifier, duplicate-selector merger, and unused `:root` variable pruner.

纯 Python 3.12 标准库实现的 CSS 主题压缩、重复选择器合并与未使用变量清理工具。

## Features / 核心功能

- **Safe Minification / 无损压缩**: Strips comments, normalizes whitespace, drops trailing semicolons, removes empty rules, and shortens 6-digit hex colors where safe (`#ffffff` -> `#fff`).
- **Selector Merging / 重复选择器合并**: Coalesces repeated top-level selectors and deduplicates overridden properties while preserving cascade order.
- **Dead `:root` Pruning / 死变量清理**: Identifies and prunes unreferenced `--*` variables (with optional keep-prefix allowlist).
- **Byte & Gzip Telemetry / 压缩统计**: Uses stdlib `gzip` to report raw and compressed byte savings.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `minify_css` | Minify a CSS stylesheet, optionally merging duplicate selectors and pruning unused `:root` vars. |
| `merge_duplicate_selectors` | Merge repeated top-level selector blocks and report collapsed declarations. |
| `find_dead_rules` | Report empty rule blocks, duplicate overridden declarations, and unused `:root` custom properties. |
| `measure_css_savings` | Compare raw UTF-8 and gzip byte sizes between original and minified CSS. |

## CLI Usage / 命令行用法

```bash
python -m src.theme_css_minify --list-tools

python -m src.theme_css_minify --tool minify_css --args '{"css": ":root { --a: #ffffff; --dead: #000000; } .btn { color: var(--a); }", "prune_unused_vars": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
