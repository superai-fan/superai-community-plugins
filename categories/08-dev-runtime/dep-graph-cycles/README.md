# Dependency Graph Cycle Detector / 模块依赖环与架构分层检测器

Pure-Python 3.12 stdlib module import graph builder, Tarjan SCC cycle detector, and architecture layering auditor.
纯 Python 3.12 标准库模块依赖图构建器、Tarjan 强连通分量循环依赖检测与架构分层审计插件。

- Homepage: <https://superai.fan/plugins/dep-graph-cycles>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **AST Import Graph**: Parses absolute, relative, lazy (in-function), and `TYPE_CHECKING`-guarded imports across multi-file Python source maps.
  **AST 依赖图解析**：离线解析多文件绝对导入、相对导入、延迟导入与 `TYPE_CHECKING` 条件导入。
- **Tarjan SCC Cycle Detection**: Identifies all circular dependency components, extracts representative cycle paths, and suggests minimal break edges.
  **Tarjan 强连通分量断环**：精确识别循环依赖环路，输出代表性路径与最小断环边建议。
- **Coupling Metrics**: Calculates afferent coupling (`fan_in`), efferent coupling (`fan_out`), instability (`I = Ce / (Ca + Ce)`), transitive blast radius, and topological build layers.
  **耦合度指标**：计算扇入、扇出、不稳定性、传递影响半径与拓扑构建层级。
- **Layering Rules & Mermaid Export**: Checks architectural boundary violations and emits clean Mermaid `flowchart LR` diagrams highlighting cycles.
  **分层规则与图导出**：校验分层越界规则并导出高亮环路的 Mermaid 流程图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_import_graph` | Parse multi-file Python sources into internal/external import nodes and edges. |
| `detect_cycles` | Run Tarjan SCC to detect cycles and recommend minimal cycle-break edges. |
| `compute_metrics` | Compute fan-in, fan-out, instability, blast radius, and topological order. |
| `check_layering` | Validate architectural layering order and explicit forbidden dependency rules. |
| `export_mermaid` | Export a Mermaid `flowchart LR` diagram with optional cycle edge highlighting. |

## CLI Usage / 命令行用法

```bash
python -m src.dep_graph_cycles --list-tools
python -m src.dep_graph_cycles --tool detect_cycles --args '{"files": {"a.py": "import b", "b.py": "import a"}}'
```

## Python API Example / Python 调用示例

```python
from src.dep_graph_cycles import handle_tool

out = handle_tool("detect_cycles", {"files": {"a.py": "import b\n", "b.py": "import a\n"}})
print(out["ok"], out["result"]["cycle_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
