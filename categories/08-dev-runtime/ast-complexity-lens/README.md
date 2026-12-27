# AST Complexity Lens / AST 代码复杂度透视仪

Pure-Python 3.12 stdlib offline AST code quality and complexity analyzer.
纯 Python 3.12 标准库离线 AST 代码质量与复杂度分析插件。

- Homepage: <https://superai.fan/plugins/ast-complexity-lens>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Complexity Metrics**: Computes McCabe cyclomatic complexity, cognitive-style nesting depth, parameter counts, and Halstead-lite volume/effort per function.
  **复杂度指标**：按函数计算 McCabe 圈复杂度、认知嵌套深度、参数数量及 Halstead-lite 指标。
- **Code Smell Hints**: Detects constant/dead branches, unreachable statements after terminators, unused imports, overly long functions, and empty exception handlers.
  **坏味道提示**：识别常量死分支、不可达语句、未使用导入、过长函数及空异常处理块。
- **Class Cohesion (LCOM-lite)**: Measures attribute sharing across methods and flags classes worth splitting.
  **类内聚度分析**：统计方法对实例属性的共享程度，识别低内聚类并给出拆分建议。
- **Multi-File Hotspot Ranking**: Ranks refactor candidates across multiple Python sources with concrete refactoring actions.
  **多文件热点排名**：跨文件汇总复杂度热点并提供可执行的重构建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_source` | Full AST metrics, smells, cohesion, and hotspots for a single Python source. |
| `analyze_files` | Batch multi-file analysis with aggregate stats and cross-file hotspot ranking. |
| `rank_hotspots` | Weighted hotspot scoring with configurable weights and refactor actions. |
| `check_cohesion` | Class cohesion matrix and LCOM4-style connected component summary. |
| `detect_code_smells` | Focused scan for dead branches, unreachable code, unused imports, and empty handlers. |

## CLI Usage / 命令行用法

```bash
python -m src.ast_complexity_lens --list-tools
python -m src.ast_complexity_lens --tool analyze_source --args '{"source": "def f(x):\n    return x + 1\n"}'
```

## Python API Example / Python 调用示例

```python
from src.ast_complexity_lens import handle_tool

out = handle_tool("analyze_source", {"source": "def add(a, b):\n    return a + b\n"})
print(out["ok"], out["result"]["summary"]["max_complexity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
