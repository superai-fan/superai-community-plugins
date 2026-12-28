# Python Circular Import Remediation Planner / Python 循环导入修复方案规划器

Pure-Python 3.12 stdlib AST remediation planner that isolates `__init__.py` re-export cycles, computes minimal cut-edge sets, and emits concrete Python refactor snippets.
纯 Python 3.12 标准库 AST 循环导入修复规划插件，识别 `__init__.py` 重导出环路、计算最小断环割边并生成可执行的重构代码建议。

- Homepage: <https://superai.fan/plugins/py-circ-import-fix>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **`__init__.py` Re-Export Cycle Isolation**: Pinpoints package initializer files that eagerly re-export submodules referencing the parent package.
  **包初始化重导出环定位**：精准识别因 `__init__.py` 急切重导出触发的循环导入。
- **Minimal Feedback-Arc Cut Set**: Computes a greedy minimal edge-cut set that breaks every detected cycle with fewest edits.
  **最小反馈弧割边集**：以最少改动边集合彻底打破全部依赖环路。
- **Usage-Aware Strategy Selection**: Inspects whether an imported symbol is used solely in type annotations (recommending `TYPE_CHECKING`), called at runtime (recommending lazy import), or shared across modules (recommending `Protocol` / shared module extraction).
  **基于用途的策略选择**：区分纯类型引用、运行时调用与共享接口，自动匹配最佳重构方案。
- **Patch Snippet Emitter**: Produces ready-to-review `TYPE_CHECKING` and function-local lazy-import patch previews.
  **补丁建议预览**：输出可直接审阅的 `TYPE_CHECKING` 与延迟导入代码片段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `plan_remediation` | Compute minimal cut edges and usage-aware refactor plans for a Python file map. |
| `find_init_cycles` | Isolate circular imports flowing through package `__init__.py` re-exports. |
| `compute_cut_set` | Return a minimal feedback-arc edge-cut set breaking all import cycles. |
| `classify_edge_usage` | Classify whether an imported symbol is annotation-only or runtime-used. |
| `simulate_fix` | Verify that applying proposed cut edges yields an acyclic (DAG) import graph. |

## CLI Usage / 命令行用法

```bash
python -m src.py_circ_import_fix --list-tools
python -m src.py_circ_import_fix --tool plan_remediation --args '{"files": {"a.py": "from b import Model\ndef f(x: Model) -> None:\n    pass\n", "b.py": "from a import f\nclass Model:\n    pass\n"}}'
```

## Python API Example / Python 调用示例

```python
from src.py_circ_import_fix import handle_tool

files = {"a.py": "import b\ndef f(x: 'b.B') -> int:\n    return 1\n", "b.py": "import a\n"}
out = handle_tool("plan_remediation", {"files": files})
print(out["ok"], out["result"]["is_fix_acyclic"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
