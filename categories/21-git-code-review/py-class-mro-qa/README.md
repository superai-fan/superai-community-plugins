# py-class-mro-qa — Python Class MRO & Override AST Auditor / Python 类继承 C3 MRO 与重写静态审计器

Pure Python 3.12 stdlib MCP plugin that statically parses Python class hierarchies via `ast.parse`, computes C3 linearization MROs, detects inconsistent inheritance graphs, diamond mixins, overridden methods missing `super()`, and signature arity drift.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态分析 Python 类继承关系并计算 C3 线性化 MRO，识别基类冲突、菱形继承、缺失 `super()` 的重写方法与参数个数漂移。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compute_module_mros` | Build class inheritance graph and compute C3 linearization MRO per class | 构建类继承图并计算每个类的 C3 MRO |
| `audit_inheritance` | Detect C3 conflicts, diamond inheritance, deep hierarchies, and override issues | 检测 MRO 冲突、菱形继承、过深层级与重写隐患 |
| `find_method_overrides` | List overridden methods with base origin, signature drift, and `super()` usage | 列出重写方法及其基类来源、签名变化与 `super()` 调用 |
| `render_mro_report` | Generate a Markdown inheritance audit report with MRO table and findings | 生成包含 MRO 列表与审计问题的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_class_mro_qa --list-tools
python -m src.py_class_mro_qa --tool compute_module_mros --args '{"source":"class Base:\n    pass\nclass Sub(Base):\n    pass\n"}'
```
