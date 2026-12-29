# SVG Sprite Bundle Auditor / SVG 图标雪碧图审计器

Pure-Python 3.12 stdlib SVG icon-sprite bundle parser, auditor, and byte-weight profiler.
纯 Python 3.12 标准库 SVG 图标雪碧图解析、审计与体积分析插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Entity-Safe Parsing**: Safely parses SVG XML via `ElementTree` while rejecting `DOCTYPE`/`ENTITY` declarations.
  **实体安全解析**：基于 `ElementTree` 解析 SVG 并阻断 `DOCTYPE`/`ENTITY` 声明。
- **Symbol & Defs Hygiene**: Detects duplicate IDs, missing `id` or `viewBox` on `<symbol>`, unused `<defs>` definitions, and risky inline elements.
  **Symbol 与 Defs 检查**：检测重复 ID、缺失 `viewBox`、未引用 `<defs>` 与危险内嵌元素。
- **Theming & `currentColor` Check**: Flags hardcoded `fill`/`stroke` hex/named colors that block dark-mode or CSS `currentColor` theming.
  **主题适配检查**：识别阻碍 `currentColor` 与暗色主题切换的硬编码颜色值。
- **Byte-Weight Profiler & HTML Cross-Check**: Ranks heaviest icons by UTF-8 bytes and flags unused symbols against supplied HTML `<use>` tags.
  **体积排行与引用核对**：按字节统计重型图标，并对照 HTML `<use>` 引用查找冗余图标。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_svg_sprite` | Extract `<symbol>`, `<defs>`, and `<use>` metadata from an SVG sprite bundle. |
| `audit_svg_sprite` | Audit sprite for duplicate IDs, missing `viewBox`, hardcoded fills, and unused defs. |
| `symbol_weight_report` | Rank symbols by serialized UTF-8 byte weight and share percentage. |
| `check_sprite_usage` | Compare sprite `<symbol>` IDs against `<use href="#...">` references in HTML. |
| `list_theme_blockers` | List elements using hardcoded `fill`/`stroke` colors instead of `currentColor`. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_sprite_audit --list-tools
python -m src.svg_sprite_audit --tool parse_svg_sprite --args '{"svg": "<svg><symbol id=\"ic-ok\" viewBox=\"0 0 24 24\"><path d=\"M0 0\"/></symbol></svg>"}'
```

## Python API Example / Python 调用示例

```python
from src.svg_sprite_audit import handle_tool

out = handle_tool("audit_svg_sprite", {"svg": '<svg><symbol id="a" viewBox="0 0 24 24"><path d="M1 1" fill="currentColor"/></symbol></svg>'})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
