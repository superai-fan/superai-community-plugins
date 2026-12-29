# MCP Tool Alias Auditor / 跨插件工具命名空间审计器

Pure-Python 3.12 stdlib cross-plugin MCP tool-name collision detector, naming-convention linter, and namespaced alias generator.
纯 Python 3.12 标准库离线跨插件 MCP 工具命名空间审计插件，支持重名与近似名检测、命名规范校验及无冲突别名生成。

- Homepage: <https://superai.fan/plugins/tool-alias-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Collision Detection**: Find exact duplicate and separator-normalized tool names across plugins in a catalog.
  **重名冲突检测**：识别跨插件完全重名与分隔符归一化冲突。
- **Similarity Audit**: Flag confusing near-duplicate names via Levenshtein edit distance (<= 2).
  **近似名检测**：通过编辑距离定位易混淆的工具名。
- **Naming Convention Lint**: Enforce `snake_case`, verb-prefix clarity, length bounds, and reserved-word bans.
  **命名规范检查**：检查小写下划线风格、长度限制与保留字冲突。
- **Namespaced Alias Maps**: Build deterministic collision-free `<prefix>__<tool>` alias maps and Markdown reports.
  **命名空间别名映射**：生成无冲突别名字典及可视化报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_tool_name_collisions` | Detect exact and normalized duplicate tool names across plugins. |
| `find_similar_tool_names` | Find near-duplicate tool names across plugins via Levenshtein distance. |
| `audit_naming_conventions` | Validate `snake_case`, length bounds, and reserved names on tool names. |
| `generate_namespaced_aliases` | Build collision-free namespaced alias maps for colliding or all tools. |
| `render_namespace_report` | Render a Markdown namespace health report summarizing findings and aliases. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_alias_audit --list-tools
python -m src.tool_alias_audit --tool detect_tool_name_collisions --args '{"catalog": [{"plugin_id": "a", "tools": ["run_check"]}, {"plugin_id": "b", "tools": ["run_check"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.tool_alias_audit import handle_tool

cat = [{"plugin_id": "superai-alpha", "tools": ["scan"]}, {"plugin_id": "superai-beta", "tools": ["scan"]}]
out = handle_tool("generate_namespaced_aliases", {"catalog": cat})
print(out["ok"], out["result"]["alias_map"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
