# SVG Icon, Badge & Shield Forge / SVG 图标网格、徽章与几何头像工坊

Pure-Python 3.12 stdlib generator for crisp SVG status badges, SHA-256 symmetric identicons, circular progress rings, icon grid sheets, and SVG security/accessibility auditing.
纯 Python 3.12 标准库 SVG 徽章、哈希几何头像、环形进度条与图标网格生成及安全审查插件。

- Homepage: <https://superai.fan/plugins/svg-icon-grid>
- License: MIT

## Features / 核心功能

- **Status Badges**: Flat, rounded, and pill key-value status shields with safe XML escaping and accessible titles.
  **状态徽章**：生成扁平/圆角/胶囊键值状态徽章并自动转义文本。
- **Geometric Identicons**: Deterministic SHA-256 hash-seeded 5x5 symmetric avatar SVGs.
  **几何头像**：基于 SHA-256 哈希生成的确定性 5×5 对称几何头像。
- **Progress Rings & Icon Sheets**: Accessible circular progress gauges and built-in vector icon sprite sheets.
  **进度环与图标网格**：输出环形进度条与内置矢量图标网格预览。
- **SVG Snippet Auditor**: Checks XML well-formedness, `viewBox`, ARIA labels, and rejects active script/event-handler elements.
  **SVG 安全审查**：检测 XML 合法性、`viewBox`、ARIA 标签与危险脚本/事件属性。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `render_badge` | Render a flat, rounded, or pill status badge SVG. |
| `render_identicon` | Render a deterministic 5x5 SHA-256 symmetric identicon SVG. |
| `render_progress_ring` | Render an accessible circular progress ring gauge SVG. |
| `render_icon_sheet` | Render a crisp SVG grid sheet of built-in vector icons. |
| `audit_svg_snippet` | Audit an SVG string for XML validity, ARIA, viewBox, and safety issues. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_icon_grid --list-tools
python -m src.svg_icon_grid --tool render_badge --args '{"label":"build","value":"passing","color":"#059669"}'
```

## Python API Example / Python 调用示例

```python
from src.svg_icon_grid import handle_tool

out = handle_tool("render_identicon", {"seed": "superai-agent", "size": 120})
print(out["ok"], out["result"]["color"], len(out["result"]["svg"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
