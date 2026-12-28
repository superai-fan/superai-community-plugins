# SVG Icon Grid & Stroke Consistency Auditor (`superai-icon-grid-auditor`)

Pure Python 3.12 stdlib SVG icon linter and icon-set consistency checker.

基于纯 Python 3.12 标准库 XML 解析的 SVG 图标网格、描边与无障碍审计工具。

## Features / 核心功能

- **Safe XML Parsing / 安全 XML 解析**: Uses `xml.etree.ElementTree` and rejects DTD/entity declarations.
- **Grid & `viewBox` Checks / 网格与视图框**: Validates square aspect ratio, integer grid bounds, and alignment with target sizes (16/20/24/32/48 px).
- **Stroke & Color Consistency / 描边与色彩规范**: Checks `stroke-width`, `stroke-linecap`, `stroke-linejoin`, hardcoded colors vs `currentColor`, and inline style overrides.
- **Path Complexity & A11y / 路径复杂度与无障碍**: Counts shape primitives and path command density, verifies `<title>` or `aria-hidden="true"`, and normalizes icons safely.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_svg` | Audit a single SVG icon against grid size, stroke, color, complexity, and accessibility rules. |
| `audit_icon_set` | Compare a batch of named SVG icons for cross-icon consistency (viewBox, stroke-width, linecap/linejoin). |
| `normalize_icon` | Normalize an SVG icon string with consistent `currentColor`, stroke attributes, and `aria-hidden` or `<title>`. |
| `icon_checklist` | Return preset design-system icon specification profiles (`ui_24`, `compact_16`, `feature_32`). |

## CLI Usage / 命令行用法

```bash
python -m src.icon_grid_auditor --list-tools

python -m src.icon_grid_auditor --tool audit_svg --args '{"svg": "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><circle cx=\"12\" cy=\"12\" r=\"9\"/></svg>"}'

python -m src.icon_grid_auditor --tool icon_checklist --args '{"profile": "ui_24"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
