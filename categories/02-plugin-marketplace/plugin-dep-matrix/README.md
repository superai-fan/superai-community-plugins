# Plugin Dependency Matrix / 插件运行能力矩阵器

Cross-catalog runtime-capability matrix inspector. Pure Python 3.12 standard library, zero network calls.

跨目录插件运行能力矩阵分析器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Inspect Python source strings via `ast` to classify stdlib vs third-party imports and flag restricted modules.
- Build cross-catalog capability matrices summarizing execution modes, compat hosts, and top stdlib modules.
- Compute common host compatibility intersections (`compat` floors) for proposed plugin bundles.
- Detect non-stdlib dependencies, restricted runtime imports, and host-incompatible plugin mixes.
- Render structured Markdown runtime-capability matrix reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `inspect_stdlib_imports` | Classify Python imports as stdlib, third-party, or restricted. | 按标准库、第三方与受限模块分类检查 Python 导入。 |
| `build_capability_matrix` | Summarize mode distribution, compat hosts, and stdlib usage. | 汇总插件集的执行模式、兼容宿主与标准库依赖分布。 |
| `compute_compat_floors` | Compute common host compatibility floor for a bundle. | 计算插件套装的公共宿主兼容交集与下限。 |
| `detect_runtime_conflicts` | Flag third-party deps, restricted imports, and compat gaps. | 检测第三方依赖、受限导入及兼容冲突。 |
| `render_dep_matrix_report` | Render a Markdown capability and conflict matrix report. | 输出 Markdown 格式的能力矩阵与冲突报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_dep_matrix --list-tools
python -m src.plugin_dep_matrix --tool inspect_stdlib_imports --args '{"source": "import json\nimport math\n"}'
```

## Python API / Python 调用示例

```python
from src.plugin_dep_matrix import handle_tool

plugins = [
    {"id": "alpha", "execution_mode": "local_bridge", "compat": ["superai", "mcp", "SuperAI"], "source": "import ast\nimport json\n"},
    {"id": "beta", "execution_mode": "cloud_mcp", "compat": ["superai", "mcp"], "source": "import math\nimport json\n"},
]
res = handle_tool("build_capability_matrix", {"plugins": plugins})
print(res["ok"], res["result"]["mode_distribution"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
