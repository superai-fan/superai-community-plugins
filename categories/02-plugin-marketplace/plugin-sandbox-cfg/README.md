# Plugin Sandbox Config Builder / 插件沙箱隔离配置器

Pure-Python 3.12 stdlib builder, validator, scorer, and differ for plugin sandbox isolation profiles.
纯 Python 3.12 标准库离线插件沙箱隔离配置插件，支持最小权限模板生成、护栏校验、隔离强度评分与变更对比。

- Homepage: <https://superai.fan/plugins/plugin-sandbox-cfg>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Preset Sandbox Profiles**: Build deterministic `strict`, `balanced`, or `cloud_mcp` isolation profiles with explicit ceilings.
  **预设沙箱模板**：生成 `strict`/`balanced`/`cloud_mcp` 三档最小权限配置。
- **Guardrail Validation**: Reject wildcard paths, parent traversal (`..`), sensitive path/key markers, network leaks in local mode, and excessive CPU/RAM/timeout limits.
  **护栏校验**：拦截通配符路径、目录穿越、敏感标记与越界资源上限。
- **Isolation Score & Diff**: Score profiles 0–100 (`A`–`F`), diff privilege widenings across revisions, and suggest tightening steps.
  **隔离评分与差异比对**：评估隔离等级并追踪权限放宽项。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_sandbox_profile` | Generate a preset sandbox isolation profile (`strict`, `balanced`, `cloud_mcp`). |
| `validate_sandbox_profile` | Validate a sandbox profile against zero-trust isolation invariants. |
| `score_isolation_strength` | Score isolation hardening strength (0–100, grade A–F). |
| `diff_sandbox_profiles` | Compare two profiles to detect privilege widenings vs tightenings. |
| `recommend_tighter_profile` | Generate least-privilege tightening recommendations for a profile. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sandbox_cfg --list-tools
python -m src.plugin_sandbox_cfg --tool build_sandbox_profile --args '{"plugin_id": "superai-demo", "preset": "strict"}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_sandbox_cfg import handle_tool

prof = handle_tool("build_sandbox_profile", {"plugin_id": "superai-demo", "preset": "strict"})["result"]
print(prof["network_enabled"], handle_tool("score_isolation_strength", {"profile": prof})["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
