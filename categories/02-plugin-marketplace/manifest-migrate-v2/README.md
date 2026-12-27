# Manifest Migrator v2 / 插件清单 v2 迁移与规范化器

Pure-Python 3.12 stdlib migrator converting legacy v1, MCP, npm-style, or custom manifests into the exact 14-key SuperAI v2 specification.
纯 Python 3.12 标准库离线清单迁移插件，将旧版 v1、MCP、npm 或自定义清单规范化为 14 键 SuperAI v2 清单并生成迁移差异与复核清单。

- Homepage: <https://superai.fan/plugins/manifest-migrate-v2>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Dialect Detection**: Auto-identify `superai_v2`, `superai_v1`, `mcp_legacy`, `npm_package`, and `custom` manifests.
  **方言自动识别**：识别五类历史与第三方清单结构。
- **Deterministic v2 Migration**: Normalize kebab-case `slug`, `superai-<slug>` `id`, SemVer `version`, `execution_mode`, `compat`, bilingual `intent_tags`, and summary bounds while flagging manual-review gaps.
  **确定性 v2 迁移**：自动归一化命名、版本、标签与摘要边界，并标注待人工复核字段。
- **Migration Diff & Batch Mode**: Generate key-by-key migration diffs (`added`, `changed`, `dropped`) and batch-migrate lists with error isolation.
  **迁移差异与批量模式**：输出逐字段差异并支持错误隔离的批量迁移。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_manifest_dialect` | Identify whether a manifest uses `superai_v2`, `superai_v1`, `mcp_legacy`, `npm_package`, or `custom`. |
| `migrate_manifest_to_v2` | Convert a legacy or custom manifest into the exact 14-key SuperAI v2 format. |
| `validate_v2_manifest` | Validate every invariant of a SuperAI v2 14-key manifest. |
| `diff_manifest_migration` | Diff a source manifest against its migrated v2 output. |
| `batch_migrate_manifests` | Migrate a list of manifests with per-item error isolation. |

## CLI Usage / 命令行用法

```bash
python -m src.manifest_migrate_v2 --list-tools
python -m src.manifest_migrate_v2 --tool detect_manifest_dialect --args '{"manifest": {"name": "demo-tool", "version": "1.0.0", "keywords": ["mcp"]}}'
```

## Python API Example / Python 调用示例

```python
from src.manifest_migrate_v2 import handle_tool

legacy = {"name": "My_Demo_Tool", "version": "0.3", "description": "Offline utility for formatting configs."}
out = handle_tool("migrate_manifest_to_v2", {"manifest": legacy})
print(out["ok"], out["result"]["migrated"]["id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
