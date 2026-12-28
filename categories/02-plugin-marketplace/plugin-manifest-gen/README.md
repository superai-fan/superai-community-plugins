# Plugin Manifest Generator / 插件清单脚手架生成器

Python AST-to-SuperAI-v2 manifest scaffolder. Pure Python 3.12 standard library, zero network calls.

基于 Python AST 的 SuperAI v2 插件清单脚手架生成器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Parse Python plugin source via `ast` to extract `PLUGIN_ID`, `TOOL_SPEC` entries, imports, and module docstring.
- Infer recommended `execution_mode` (`local_bridge`, `cloud_mcp`, or `hybrid`) from AST signals with rationale.
- Scaffold exact 14-key `superai-plugin.json` manifests with case-insensitively unique bilingual tags.
- Validate manifest dicts against the full SuperAI-v2 14-key contract.
- Diff existing manifests against source AST facts to detect ID, tool, or mode drift.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_plugin_ast_info` | Parse Python source to extract plugin metadata and tool specs. | 解析 Python 源码提取插件标识与工具声明。 |
| `infer_execution_mode` | Infer `local_bridge`, `cloud_mcp`, or `hybrid` from AST cues. | 根据语法树特征推断插件执行模式。 |
| `scaffold_manifest_v2` | Draft a compliant 14-key `superai-plugin.json` object. | 生成符合 14 字段规范的插件清单草稿。 |
| `validate_manifest_v2` | Strictly validate an existing manifest dictionary. | 严格校验现有插件清单是否满足 v2 契约。 |
| `diff_manifest_vs_ast` | Detect drift between a manifest and its Python implementation. | 比对清单文件与源码 AST 之间的漂移差异。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_manifest_gen --list-tools
python -m src.plugin_manifest_gen --tool validate_manifest_v2 --args '{"manifest": {"id": "superai-demo", "slug": "demo"}}'
```

## Python API / Python 调用示例

```python
from src.plugin_manifest_gen import handle_tool

sample = 'PLUGIN_ID = "superai-demo-kit"\nTOOL_SPEC = [{"name": "ping_tool", "description": "Check state."}]\n'
draft = handle_tool("scaffold_manifest_v2", {"source": sample, "slug": "demo-kit", "category": "插件市场与管理"})
print(draft["ok"], draft["result"]["validation"]["valid"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
