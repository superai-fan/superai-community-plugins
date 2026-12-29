# py-lint-cognitive — Python Function Cohesion & Coupling Lens / Python 类内聚度与函数耦合度静态分析器

Pure Python 3.12 stdlib MCP plugin that statically analyzes Python ASTs to measure LCOM-style class cohesion (Lack of Cohesion of Methods), function afferent/efferent coupling, god-class indicators, and method-group split suggestions.

纯 Python 3.12 标准库实现的 MCP 插件，基于 `ast.parse` 静态计算 Python 类的 LCOM4 内聚度连通分量、函数扇入/扇出耦合度、上帝类警示及拆分重构建议。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `analyze_class_cohesion` | Compute LCOM4 connected components, shared attribute access, and god-class hints | 计算类的 LCOM4 连通分量、共享属性数与上帝类提示 |
| `analyze_function_coupling` | Compute fan-in (afferent), fan-out (efferent), and instability per function | 计算模块内函数的扇入/扇出耦合度与不稳定指数 |
| `suggest_class_splits` | Propose candidate split groups for low-cohesion classes using shared `self.*` state | 基于共享 `self.*` 状态为低内聚类输出拆分方案 |
| `render_architecture_report` | Render a Markdown report covering cohesion, coupling, and split advice | 生成包含内聚度、耦合度与拆分建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_lint_cognitive --list-tools
python -m src.py_lint_cognitive --tool analyze_class_cohesion --args '{"source":"class Box:\n    def get_a(self):\n        return self.a\n    def get_b(self):\n        return self.b\n"}'
```
