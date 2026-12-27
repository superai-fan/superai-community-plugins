# Docker Compose Board / 容器编排拓扑看板

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-docker-compose-board`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/docker-compose-board](https://superai.fan/plugins/docker-compose-board)

## Overview / 概述

**Docker Compose Board** is an offline Python 3.12 stdlib analyzer for container compose manifests (YAML subset or JSON). It resolves dependency graphs and startup order, detects port/volume/name collisions, performs security linting, and renders ASCII or Mermaid topology boards.

**容器编排拓扑看板**是一款离线的纯 Python 3.12 标准库容器编排清单分析工具，支持解析 YAML/JSON 清单、推导依赖关系与启动顺序、检测端口/卷/容器名冲突、执行安全规则检查，并输出 ASCII 或 Mermaid 拓扑看板。

## Features / 核心功能

- Parse compose YAML subsets or JSON manifests with zero external dependencies.
- Topological startup ordering with cycle and missing-dependency detection.
- Collision checks for host ports, writable volume mounts, and container names.
- Security lint rules: `privileged`, `host` network mode, untagged/`:latest` images, literal secret env values, sensitive host mounts, and restart policy checks.
- Clean Mermaid (`flowchart LR`) and ASCII topology board renderers.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `parse_compose_manifest` | Parse a manifest and detect dependencies, cycles, and collisions. |
| `lint_compose_security` | Report security findings with severity ratings. |
| `render_topology_board` | Output a Mermaid or ASCII topology diagram. |

## CLI Usage / 命令行用法

```bash
python src/docker_compose_board.py --list-tools
python src/docker_compose_board.py --tool render_topology_board --args '{"manifest":{"services":{"web":{"image":"nginx:1.27","ports":["8080:80"],"depends_on":["api"]},"api":{"image":"python:3.12"}}},"format":"mermaid"}'
```

## Python API Example / Python 调用示例

```python
from src.docker_compose_board import handle_tool

manifest = {"services": {"api": {"image": "python:3.12-slim", "restart": "unless-stopped"}}}
res = handle_tool("lint_compose_security", {"manifest": manifest})
print(res["result"]["finding_count"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
