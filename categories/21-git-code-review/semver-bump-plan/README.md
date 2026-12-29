# semver-bump-plan — Workspace Multi-Package Linked Bump Plan / 多子包联动版本升级与发布顺序规划器

Pure Python 3.12 stdlib MCP plugin that propagates SemVer bumps across monorepo workspace dependency graphs in `independent` or `fixed` mode, detects dependency cycles, and computes parallel topological release waves.

纯 Python 3.12 标准库实现的 MCP 插件，在单仓多子包依赖图中按 `independent` 或 `fixed` 模式联动计算 SemVer 版本递增，检测循环依赖并规划并行拓扑发布波次。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `plan_workspace_bumps` | Propagate requested bumps across workspace deps and compute next SemVer versions | 在工作区依赖图上传播版本升级并计算各子包新版本号 |
| `compute_release_waves` | Topologically group affected packages into parallel publish waves and detect cycles | 对受影响子包执行拓扑分层并检测循环依赖 |
| `detect_version_cycles` | Inspect a workspace package graph for circular dependencies | 检测工作区子包依赖图中的环路 |
| `render_bump_plan_md` | Generate a Markdown release-wave and package bump summary | 生成包含升级明细与发布波次的 Markdown 规划报告 |

## CLI Usage / 命令行用法

```bash
python -m src.semver_bump_plan --list-tools
python -m src.semver_bump_plan --tool plan_workspace_bumps --args '{"packages":[{"name":"core","version":"1.2.0","deps":[]},{"name":"cli","version":"1.0.0","deps":["core"]}],"bumps":{"core":"minor"}}'
```
