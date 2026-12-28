# Monorepo Architecture Skill Kit / Monorepo 架构评审技能包

Pure-Python 3.12 stdlib monorepo package-boundary, CODEOWNERS, shared-library blast-radius, and affected-target CI review toolkit.
纯 Python 3.12 标准库实现的 Monorepo 包边界与构建权属评审技能包。

- Homepage: <https://superai.fan/plugins/monorepo-arch-kit>
- License: MIT

## Features / 核心功能

- **CODEOWNERS Audit**: Checks package coverage, missing owners, wildcard overuse, and duplicate patterns.
  **CODEOWNERS 覆盖审计**：检测无归属包、重复规则与泛通配。
- **Layer Boundary Rules**: Enforces strict top-down dependency direction across architectural layers.
  **分层依赖校验**：拦截逆向或越层包引用。
- **Blast-Radius Tracer**: Computes transitive reverse dependents for changed packages and flags wide-impact hubs.
  **影响范围追踪**：计算变更引发的下游受影响目标及百分比。
- **Affected-CI Auditor**: Validates incremental targeting, caching, concurrency, and root-file fallback triggers.
  **增量 CI 审计**：检查受影响构建与缓存配置。
- **Markdown Report Export**: Generates a shareable monorepo review report.
  **评审报告导出**：输出规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_codeowners` | Validate CODEOWNERS rules against repository package paths. |
| `check_layer_boundaries` | Flag forbidden upward or cross-layer package dependencies. |
| `compute_blast_radius` | Compute affected downstream packages from changed targets. |
| `audit_affected_ci` | Audit affected-target CI rules, caching, and fallback config. |
| `render_boundary_report` | Render a Markdown monorepo architecture review report. |

## CLI Usage / 命令行用法

```bash
python -m src.monorepo_arch_kit --list-tools
python -m src.monorepo_arch_kit --tool compute_blast_radius --args '{"changed": ["core"], "graph": {"app": ["core"], "core": []}}'
```

## Python API Example / Python 调用示例

```python
from src.monorepo_arch_kit import handle_tool

out = handle_tool("audit_codeowners", {"rules": ["packages/billing/ @billing"], "packages": ["packages/billing/", "packages/auth/"]})
print(out["ok"], out["result"]["unowned"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
