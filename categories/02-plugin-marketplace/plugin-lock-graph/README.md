# Plugin Lockfile & Graph Resolver / 插件依赖锁与拓扑解析器

Pure-Python 3.12 stdlib lockfile builder, SHA-256 integrity verifier, topological install-order resolver, conflict detector, and upgrade impact differ.
纯 Python 3.12 标准库离线插件依赖锁文件与依赖图分析插件，支持 SHA-256 完整性校验、分层拓扑排序、版本冲突检测与升级影响面评估。

- Homepage: <https://superai.fan/plugins/plugin-lock-graph>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deterministic Lockfile Builder**: Compute canonical SHA-256 integrity digests and emit reproducible lockfiles with layered install waves.
  **确定性锁文件构建**：计算规范化 SHA-256 完整性摘要，输出含分层安装顺序的可复现锁文件。
- **Integrity Verification**: Compare lockfile digests against supplied artifact/manifest contents to catch tampering, missing packages, and unpinned specs.
  **完整性校验**：比对锁文件摘要与产物内容，识别篡改、缺失与未锁定依赖。
- **Topological Install Order**: Resolve dependency DAGs with Kahn's algorithm, group independent install waves, and report exact circular cycles.
  **拓扑安装顺序**：使用 Kahn 算法输出可并行安装波次，并精确定位循环依赖路径。
- **Conflict & Blast-Radius Analysis**: Detect diamond dependencies, incompatible SemVer ranges, and transitive dependents affected by upgrades.
  **冲突与影响面分析**：检测菱形依赖、版本约束冲突，并计算锁文件升级的传递影响范围。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_lockfile` | Build a deterministic plugin lockfile with SHA-256 hashes, conflicts, and install order. |
| `verify_lockfile` | Verify lockfile integrity digests against supplied artifact payloads. |
| `resolve_install_order` | Compute topological install order, parallel waves, and cycle paths. |
| `detect_conflicts` | Detect diamond dependencies, missing packages, and version constraint conflicts. |
| `diff_lockfiles` | Diff two lockfiles and compute upgrade/downgrade/hash-change blast radius. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_lock_graph --list-tools
python -m src.plugin_lock_graph --tool resolve_install_order --args '{"graph": {"app": ["auth", "cache"], "auth": ["core"], "cache": ["core"], "core": []}}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_lock_graph import handle_tool

out = handle_tool("build_lockfile", {
    "plugins": [
        {"id": "core", "version": "1.0.0", "dependencies": {}},
        {"id": "app", "version": "2.0.0", "dependencies": {"core": "^1.0.0"}},
    ]
})
print(out["ok"], out["result"]["install_order"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
