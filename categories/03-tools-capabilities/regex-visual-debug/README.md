# Regex Visual Debug · 正则可视化调试器

Pure-Python 3.12 stdlib regex debugger providing match span highlighting, capture group tables, replacement previews, and static ReDoS risk analysis.

纯 Python 3.12 标准库实现的正则可视化调试插件，提供匹配范围高亮、捕获组明细表、替换预览及静态 ReDoS 风险评估。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Highlight regex matches using brackets, Markdown bold/code, or escaped HTML `<mark>` tags.
- Detailed match table with start/end offsets, indexed groups, and named groups.
- Safe replacement preview showing substitution counts and individual replacements.
- Static ReDoS risk estimator flagging nested quantifiers, overlapping alternations, huge bounds, and backreferences.

- 支持括号、Markdown、转义 HTML `<mark>` 三种匹配高亮模式。
- 输出匹配起止位置、序号捕获组及命名捕获组表格。
- 替换预览返回替换次数与逐项差异。
- 静态 ReDoS 风险评估可识别嵌套量词、重叠分支、超大重复上限与反向引用。

## MCP / SuperAI Tools

- `inspect_regex`: Match pattern against text with spans, groups, and highlighted output.
- `preview_replace`: Preview regex substitution without mutating source files.
- `analyze_redos`: Estimate backtracking ReDoS risk statically before matching untrusted input.

## CLI Usage / 命令行用法

```bash
python -m src.regex_visual_debug --list-tools
python -m src.regex_visual_debug --tool analyze_redos --args '{"pattern":"(a+)+$"}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool(
    "inspect_regex",
    {"pattern": r"(?P<user>[a-z]+)@(?P<host>[a-z.]+)", "text": "mail: alice@example.com"},
)
print(res["result"]["highlighted"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
