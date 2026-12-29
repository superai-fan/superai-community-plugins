# Tool Compatibility Matrix / 跨宿主工具兼容矩阵评估器

Pure-Python 3.12 stdlib compatibility matrix evaluator for plugins targeting `superai`, `mcp`, `SuperAI`, and `skill_md` hosts.
纯 Python 3.12 标准库跨宿主插件兼容矩阵评估插件，面向 `superai`、`mcp`、`SuperAI` 与 `skill_md` 四类运行时规范。

- Homepage: <https://superai.fan/plugins/tool-compat-matrix>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Declaration Validation**: Verify `compat`, `execution_mode`, required manifest keys, and optional runtime capabilities against host contracts.
  **声明校验**：校验 `compat`、`execution_mode`、必备字段与运行时能力是否符合宿主规范。
- **Cross-Host Matrix**: Evaluate one or more plugins across `superai`, `mcp`, `SuperAI`, and `skill_md`, returning `supported` / `partial` / `unsupported` verdicts with blockers.
  **跨宿主矩阵**：批量评估插件在各宿主上的兼容状态与阻塞原因。
- **Mode & Feature Mismatch Detection**: Identify conflicts between execution modes (`local_bridge`, `cloud_mcp`, `hybrid`, `skill_md`) and declared capabilities.
  **模式冲突检测**：识别执行模式、协议声明与所需能力之间的不匹配项。
- **Migration Checklist & Python Runtime Check**: Generate step-by-step host migration checklists and verify `python_requires` specifiers against candidate runtimes.
  **迁移清单与 Python 版本矩阵**：生成面向目标宿主的迁移清单并校验 Python 版本兼容性。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_compat_declaration` | Validate a plugin manifest's host compatibility declarations. |
| `evaluate_compat_matrix` | Compute a compatibility matrix for plugins across target hosts. |
| `detect_mode_mismatches` | Detect mismatches between `execution_mode`, `compat`, and required capabilities. |
| `generate_migration_checklist` | Generate an actionable migration checklist for a target host or mode. |
| `check_python_runtime_matrix` | Evaluate `python_requires` and stdlib features against candidate Python versions. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_compat_matrix --list-tools
python -m src.tool_compat_matrix --tool check_python_runtime_matrix --args '{"python_requires": ">=3.11", "stdlib_features": ["tomllib"]}'
```

## Python API Example / Python 调用示例

```python
from src.tool_compat_matrix import handle_tool

manifest = {"id": "superai-demo", "execution_mode": "local_bridge", "compat": ["superai", "mcp", "SuperAI"]}
out = handle_tool("evaluate_compat_matrix", {"manifests": [manifest]})
print(out["ok"], out["result"]["summary"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
