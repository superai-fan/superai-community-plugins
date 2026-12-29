# Transitive Dependency Tree & Diamond QA (`semver-dep-tree`)

传递依赖树解析与菱形冲突检测器 — Pure Python stdlib MCP plugin resolving declarative transitive dependency graphs to measure tree depth, detect circular edges and diamond SemVer version conflicts, and suggest minimal upgrade paths.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `resolve_dep_tree` | Traverse a dependency graph from roots computing max depth, unique packages, and cycles. | 从根包遍历传递依赖图，计算最大深度、唯一包数与循环依赖。 |
| `detect_diamond_conflicts` | Identify shared transitive packages required at incompatible SemVer major/range versions. | 检测多个上游依赖对同一传递包存在不兼容版本要求的菱形冲突。 |
| `suggest_upgrade_paths` | Recommend minimal target versions that satisfy conflicting constraints across the tree. | 为存在菱形冲突的包推荐最简收敛升级版本或路径。 |
| `render_dep_tree_report` | Output a Markdown dependency-tree QA report with ASCII tree rendering. | 生成带 ASCII 依赖树与冲突摘要的 Markdown 审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.semver_dep_tree --list-tools
python -m src.semver_dep_tree --tool detect_diamond_conflicts --args '{"graph":{"root":{"a":"1.0.0","b":"1.0.0"},"a":{"c":"1.2.0"},"b":{"c":"2.1.0"},"c":{}},"roots":["root"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure graph resolution over caller-provided JSON; zero network, filesystem, or subprocess access.
