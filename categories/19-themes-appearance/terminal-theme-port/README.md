# Cross-Terminal Color Theme Porter (`superai-terminal-theme-port`)

Bidirectional theme compiler and ANSI contrast auditor built with pure Python 3.12 standard library.

纯 Python 3.12 标准库实现的跨终端配色主题双向转换与对比度审计工具。

## Supported Formats / 支持格式

- `base16` (YAML-style text or JSON dict)
- `windows_terminal` (JSON scheme)
- `alacritty` (TOML via stdlib `tomllib`)
- `ghostty` (config text)
- `kitty` (config text)
- `wezterm` (TOML color scheme)
- `vscode` (Workbench theme JSON)

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `convert_theme` | Parse a theme from any supported format and emit it in a target format. |
| `export_bundle` | Compile a single theme into multiple target formats in one pass. |
| `audit_theme_contrast` | Audit WCAG 2.1 contrast for foreground, cursor, selection, and all 16 ANSI colors with remediation suggestions. |
| `list_formats` | Return supported formats, ANSI-to-Base16 mapping table, and sample palette. |

## CLI Usage / 命令行用法

```bash
python -m src.terminal_theme_port --list-tools

python -m src.terminal_theme_port --tool list_formats --args '{}'

python -m src.terminal_theme_port --tool convert_theme --args '{"source_format": "base16", "target_format": "ghostty", "content": {"scheme": "Dusk", "palette": {"base00": "#1b1f27"}}}'

python -m src.terminal_theme_port --tool audit_theme_contrast --args '{"source_format": "base16", "min_ratio": 4.5}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
