# Sandboxed Jinja-Lite Template Engine / 安全沙盒 Jinja-Lite 模板引擎

Pure-Python 3.12 stdlib safe template engine for text and Markdown generation with zero dynamic code execution and zero network calls.
纯 Python 3.12 标准库安全沙盒文本/Markdown 模板渲染器，完全基于受限语法树解释器实现，拒绝任意代码执行与 dunder 属性访问。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Zero-Execution Sandbox**: Strictly interprets `{{ var }}`, `{% if %}`, `{% for %}`, and `{# comments #}` using safe dict/list lookups and blocks all dunder (`__*__`) segments.
  **零动态执行沙盒**：采用自研 AST 解释器，彻底屏蔽危险属性访问与任意表达式执行。
- **Rich Filter Pipelines**: Supports `upper`, `lower`, `title`, `trim`, `default`, `join`, `replace`, `escape`, `length`, `sort`, `reverse`, `first`, `last`, `round`, `truncate`, `indent`, and `json`.
  **丰富过滤器管道**：支持链式过滤与带参数过滤器调用。
- **Static Analysis & Linting**: Extracts referenced variables/paths/filters, detects unbalanced block tags, unknown filters, and missing context keys.
  **静态审查与变量提取**：自动检查标签配对、未知过滤器与缺失变量。
- **Batch Rendering**: Renders one template over multiple context payloads with per-record error isolation.
  **批量渲染**：支持多上下文批量渲染与单条错误隔离。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `render_template` | Render a Jinja-lite template with context dict, strict-undefined, and autoescape options. |
| `extract_variables` | Extract root variables, dotted paths, loop vars, and filters used in a template. |
| `lint_template` | Validate template syntax, balanced tags, filters, and undefined variables. |
| `batch_render` | Render a template across a list of context objects with error tracking. |
| `list_filters` | List all built-in safe filter names and descriptions. |

## CLI Usage / 命令行用法

```bash
python -m src.template_jinja_lite --list-tools
python -m src.template_jinja_lite --tool render_template --args '{"template": "Hello {{ name | upper }}!", "context": {"name": "superai"}}'
```

## Python API Example / Python 调用示例

```python
from src.template_jinja_lite import handle_tool

out = handle_tool(
    "render_template",
    {"template": "{% for t in tags %}- {{ t }}\n{% endfor %}", "context": {"tags": ["fast", "safe"]}},
)
print(out["ok"], out["result"]["rendered"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
