# Workspace Package Dependency & Build Orderer (`monorepo-pkg-graph`)

Monorepo 子包依赖图与拓扑构建器 — Pure Python stdlib MCP plugin for planning parallel topological build/test levels across workspace packages, detecting external dependency version skew, and computing affected downstream packages from changed files.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_build_levels` | Group workspace packages into parallelizable topological build/test waves using Kahn's algorithm. | 使用 Kahn 算法将工作区子包划分为可并行构建/测试的拓扑层级。 |
| `detect_version_skew` | Find external dependencies pinned to conflicting versions across workspace packages. | 检测工作区子包之间存在冲突版本的第三方依赖偏移。 |
| `trace_downstream_impact` | Compute directly changed packages and all transitively impacted downstream dependents. | 根据变更子包计算直接与传递受影响的下游子包集合。 |
| `render_workspace_report` | Render a Markdown build-order and health report with Mermaid package diagram. | 生成包含构建波次、版本偏移与 Mermaid 依赖图的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.monorepo_pkg_graph --list-tools
python -m src.monorepo_pkg_graph --tool plan_build_levels --args '{"packages":[{"name":"core","dependencies":{}},{"name":"api","dependencies":{"core":"1.0.0"}}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `json`, `typing`).
- Pure graph computation over caller-supplied JSON manifests; zero filesystem or network access.
