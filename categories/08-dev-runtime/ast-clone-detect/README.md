# AST Code Clone Detector (`ast-clone-detect`)

Pure-Python AST Type-1 and Type-2 structural code-clone detector, zero network calls, zero third-party dependencies.

纯 Python AST Type-1 / Type-2 结构化重复代码检测器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Type-1 Exact Structural Clones**: Detects identical AST shapes across functions and statement blocks ignoring whitespace and comments.
- **Type-2 Renamed/Parameterized Clones**: Normalizes variable names, parameter names, and constant literals before subtree hashing.
- **Multi-File Clone Clustering**: Groups duplicate functions across `{path, source}` batches and reports estimated duplicated lines.
- **Similarity Scoring**: Computes Jaccard similarity over canonical AST token shingles for near-clone pairs.
- **Extraction Refactor Hints**: Identifies differing identifiers and literals between clones to suggest parameterized helper functions.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `detect_clones` | Detect Type-1 and Type-2 clone clusters across a single Python source string. |
| `detect_clones_batch` | Scan multiple `{path, source}` Python files and cluster duplicated functions. |
| `compare_functions` | Compute canonical AST similarity and parameter diff between two Python functions. |
| `compute_duplication_ratio` | Report duplicated AST node/line ratio and clone severity tier. |
| `suggest_extractions` | Emit helper-function signature suggestions for detected clone clusters. |

## CLI Usage / 命令行用法

```bash
python -m src.ast_clone_detect --list-tools
python -m src.ast_clone_detect --tool compute_duplication_ratio --args '{"source": "def f(x):\n    y = x + 1\n    return y * 2\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def sum_orders(orders):
    total = 0
    for item in orders:
        total += item.price
    return total

def sum_invoices(invoices):
    acc = 0
    for row in invoices:
        acc += row.price
    return acc
"""

res = handle_tool("detect_clones", {"source": code, "mode": "type2"})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["cluster_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
