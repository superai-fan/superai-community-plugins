# Python AST Taint-Flow Scanner / Python AST 污点流分析器

Pure-Python 3.12 stdlib intra-procedural source-to-sink taint tracker for static security reviews.
纯 Python 3.12 标准库过程内污点追踪插件，面向静态代码安全审查。

- Homepage: <https://superai.fan/plugins/sast-taint-lite>
- License: MIT

## Features / 核心功能

- **Intra-Procedural Taint Propagation**: Tracks untrusted function parameters and request-like sources through assignments, augmented assignments, f-strings, `.format()`, `%`, and binary operations.
  **过程内污点传播**：追踪函数参数与外部输入经赋值、格式化与字符串拼接的传播链路。
- **Sanitizer Awareness**: Recognizes safe sanitizers such as `shlex.quote`, `html.escape`, `int`, `float`, `Path.name`, and `re.escape` to suppress false positives.
  **净化函数识别**：识别常见转义与类型收敛函数，降低静态分析误报。
- **Sink Categorization & Hotspots**: Flags dynamic code evaluation, shell execution, unsafe deserialization, SQL formatting, and path-join sinks with line numbers and remediation hints.
  **危险汇聚点分级**：按动态代码、命令执行、反序列化、SQL 与路径风险分级汇总。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_taint_flows` | Analyze a single Python module string for source-to-sink taint flows. |
| `scan_python_bundle` | Scan a mapping of filename->Python source files and aggregate verdicts. |
| `list_taint_rules` | Return active sink categories, severities, and recognized sanitizers. |
| `summarize_hotspots` | Rank files and functions with the highest taint-finding density. |
| `suggest_sanitizers` | Suggest defensive sanitizer replacements for finding rule IDs. |

## CLI Usage / 命令行用法

```bash
python -m src.sast_taint_lite --list-tools
python -m src.sast_taint_lite --tool list_taint_rules --args '{}'
```

## Python API Example / Python 调用示例

```python
from src.sast_taint_lite import handle_tool

out = handle_tool("scan_taint_flows", {
    "code": "def greet(user_input):\n    return user_input.strip()\n"
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
