# Role Bundle Pack Builder / 角色插件合集打包器

Pure-Python 3.12 stdlib builder for curated role-based plugin starter packs (`dev`, `ops`, `sec`, `creator`).
纯 Python 3.12 标准库离线角色插件合集构建插件，支持按角色组装、依赖与重叠体检、模式均衡与确定性安装清单生成。

- Homepage: <https://superai.fan/plugins/tier-bundle-pack>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Role-Based Assembly**: Match catalog entries against `dev`, `ops`, `sec`, or `creator` profiles to assemble curated starter packs.
  **角色化组装**：根据预设角色关键词与分类筛选精选合集。
- **Composition Audit**: Detect missing declared dependencies and high intent-tag overlaps across selected plugins.
  **合集组成审计**：识别缺失依赖与高度重叠的能力标签。
- **Execution-Mode Balancing**: Measure `local_bridge` / `cloud_mcp` / `hybrid` / `skill_md` distribution and warn when skewed.
  **模式均衡检查**：统计执行模式占比并给出均衡建议。
- **Install Manifest & Diff**: Emit SHA-256 stamped dependency-first install manifests and compare starter packs.
  **安装清单与差异比对**：生成带摘要的确定性安装清单并对比两套合集。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_role_bundle` | Assemble a curated starter pack for `dev`, `ops`, `sec`, or `creator`. |
| `audit_bundle_composition` | Check missing dependencies, tag overlaps, and mode distribution. |
| `balance_execution_modes` | Evaluate execution-mode skew across a plugin bundle. |
| `emit_install_manifest` | Generate a deterministic dependency-first install manifest with SHA-256 digest. |
| `compare_starter_packs` | Diff two starter packs showing shared and exclusive plugins. |

## CLI Usage / 命令行用法

```bash
python -m src.tier_bundle_pack --list-tools
python -m src.tier_bundle_pack --tool build_role_bundle --args '{"role": "sec", "catalog": [{"id": "superai-audit", "category": "安全与权限", "intent_tags": ["security", "audit"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.tier_bundle_pack import handle_tool

out = handle_tool("build_role_bundle", {"role": "dev", "catalog": [{"id": "superai-ast", "category": "开发与运行时", "intent_tags": ["ast", "lint"]}]})
print(out["ok"], out["result"]["selected_ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
