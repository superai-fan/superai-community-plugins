# Python Import Layer Checker (`py-import-layer`)

Pure-Python AST architectural layering checker, zero network calls, zero third-party dependencies.

纯 Python AST 分层架构依赖检查器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Allowed Dependency Direction Rules**: Enforce layered DAG order such as `["api", "service", "domain"]` where upper layers may import lower layers, never the reverse.
- **Explicit Forbidden Edge Rules**: Ban specific `source_layer -> target_layer` imports even when adjacent.
- **Relative & Absolute Import Resolution**: Resolves `from ..domain import models` relative imports cleanly against module paths.
- **Violation Graph & Mermaid Export**: Outputs aggregated layer-to-layer edges and a Mermaid flowchart highlighting illegal edges.
- **Architecture Coupling Score**: Computes fan-in/fan-out per layer and a 0–100 architectural hygiene score.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `check_layer_rules` | Validate `{module, source}` files against `layers` order and `forbidden_edges`. |
| `build_layer_graph` | Construct the resolved layer-to-layer and module-to-module dependency graph. |
| `find_layer_violations` | Return detailed line-level illegal import violations with remediation guidance. |
| `render_layer_mermaid` | Generate a Mermaid `flowchart LR` highlighting allowed vs violated layer edges. |
| `score_layer_coupling` | Compute per-layer fan-in, fan-out, instability index, and overall compliance score. |

## CLI Usage / 命令行用法

```bash
python -m src.py_import_layer --list-tools
python -m src.py_import_layer --tool check_layer_rules --args '{"layers": ["api", "service", "domain"], "modules": [{"module": "app.domain.user", "source": "from app.api import routes\n"}]}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

res = handle_tool(
    "check_layer_rules",
    {
        "layers": ["api", "service", "domain"],
        "modules": [
            {"module": "app.api.handler", "source": "from app.service import orders\n"},
            {"module": "app.domain.order", "source": "from app.api import handler\n"},
        ],
    },
)
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["violation_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
