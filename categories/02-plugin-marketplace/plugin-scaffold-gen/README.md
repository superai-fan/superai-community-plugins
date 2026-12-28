# Plugin Scaffold Generator / 插件脚手架生成器

**ID:** `superai-plugin-scaffold-gen`  
**Category:** 插件市场与管理  
**Execution Mode:** `local_bridge`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Plugin Scaffold Generator builds clean-room, pure-Python 3.12 standard-library plugin skeletons compliant with the SuperAI v2 14-key manifest specification, complete with MIT license, bilingual `README.md`, `src/` module with MCP tool specs, optional `SKILL.md` for `skill_md` plugins, and a starter `pytest` suite.

插件脚手架生成器用于创建符合 SuperAI v2 14 字段规范的净室纯 Python 3.12 标准库插件骨架，自动包含 MIT 许可证、中英文 `README.md`、`src/` 工具模块、面向 `skill_md` 模式的 `SKILL.md` 以及 `pytest` 测试套件。

## Features / 核心特性

- **Slug & naming validation / 命名校验**: Validates kebab-case slugs and derives canonical `id`, Python module name, and `https://superai.fan/plugins/<slug>` homepage.
- **In-memory planning / 内存级模板预览**: Returns the full `{relative_path: content}` map before writing any file to disk.
- **Safe materialized output / 安全落盘**: Writes into a contained target directory without overwriting existing files unless `overwrite` is explicitly enabled.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_slug` | Validate a plugin slug and compute canonical plugin ID, module name, and homepage URL. |
| `plan_scaffold` | Render the full clean-room plugin file map in memory without modifying the filesystem. |
| `write_scaffold` | Safely write a planned scaffold into `output_dir/<slug>` with containment checks. |

## CLI Usage / 命令行用法

```text
python src/plugin_scaffold_gen.py --list-tools
python src/plugin_scaffold_gen.py --tool validate_slug --args '{"slug":"my-demo-plugin"}'
python src/plugin_scaffold_gen.py --tool plan_scaffold --args '{"slug":"my-demo-plugin","name_en":"My Demo","name_zh":"示例插件","category":"插件市场与管理","execution_mode":"cloud_mcp","summary_en":"A clean demo plugin for SuperAI.","summary_zh":"用于 SuperAI 的示例插件。","intent_tags":["demo","示例"]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_scaffold_gen import handle_tool

info = handle_tool("validate_slug", {"slug": "my-demo-plugin"})
assert info["ok"] is True and info["result"]["module_name"] == "my_demo_plugin"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
