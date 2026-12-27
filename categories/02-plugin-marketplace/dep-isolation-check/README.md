# Dependency & Isolation Checker / 依赖冲突与隔离健康检查器

**ID:** `superai-dep-isolation-check`  
**Category:** 插件市场与管理  
**Execution Mode:** `local_bridge`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Dependency & Isolation Checker resolves SemVer/PEP440-style version constraints across a set of plugins, detects missing dependencies, version mismatches, explicit conflicts, and circular dependency graphs, computes a deterministic topological load order, and audits runtime isolation health.

依赖冲突与隔离健康检查器用于解析插件间的 SemVer/PEP440 版本约束，识别缺失依赖、版本不兼容、显式冲突与循环依赖，生成确定性拓扑加载顺序，并评估插件运行时隔离健康度。

## Features / 核心特性

- **Constraint evaluator / 约束解析器**: Supports `==`, `!=`, `>=`, `<=`, `>`, `<`, `~=`, `^`, `~`, `*`, and comma-separated AND clauses across SemVer and PEP440-style release tuples.
- **Dependency graph solver / 依赖图求解**: Reports missing deps, version conflicts, explicit conflicts, DFS cycles, and deterministic topological load order.
- **Isolation health audit / 隔离健康检查**: Flags namespace collisions, duplicate port bindings, overlapping storage roots, shared global state, and risky permission combinations, returning a 0–100 score.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `resolve_constraints` | Validate dependency constraints, detect cycles/conflicts, and compute topological load order. |
| `check_isolation` | Audit plugin declarations for namespace, port, storage, global state, and permission collisions. |
| `evaluate_spec` | Check whether a concrete version satisfies a SemVer/PEP440 constraint string. |

## CLI Usage / 命令行用法

```text
python src/dep_isolation_check.py --list-tools
python src/dep_isolation_check.py --tool evaluate_spec --args '{"version":"1.4.2","constraint":">=1.2,<2.0"}'
python src/dep_isolation_check.py --tool check_isolation --args '{"plugins":[]}'
```

## Python API Example / Python 调用示例

```python
from src.dep_isolation_check import handle_tool

res = handle_tool("evaluate_spec", {"version": "1.4.2", "constraint": "^1.2.0"})
assert res["ok"] is True and res["result"]["satisfied"] is True
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
