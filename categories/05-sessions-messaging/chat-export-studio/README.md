# Chat Export Studio / 会话多格式导出工坊

Zero-trust offline transcript exporter converting chat conversations into formatted Markdown, printable self-contained HTML, and structured CSV.

零信任离线会话导出工具，可将聊天记录转换为排版清晰的 Markdown、纯内置样式且转义的可打印 HTML 以及结构化 CSV。

## Features / 核心特性

- **Markdown Export**: Clean front-matter metadata, role headings, optional timestamps, and speaker summary.
- **Self-Contained HTML**: Printable light-theme layout using inline CSS only—zero external assets, zero scripts, strict `html.escape()` on all text.
- **Structured CSV**: RFC-4180 compliant output with formula-injection neutralization option (`=`, `+`, `-`, `@`).

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `export_markdown` | Render conversation transcript as structured Markdown with metadata header. |
| `export_html` | Render conversation transcript as printable self-contained HTML (inline CSS, escaped). |
| `export_csv` | Render conversation transcript as structured CSV rows with safe spreadsheet escaping. |

## CLI Usage / 命令行用法

```bash
python -m src.chat_export_studio --list-tools
python -m src.chat_export_studio --tool export_markdown --args '{"title":"Demo","messages":[{"role":"user","content":"Hi"}]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "export_html",
    {
        "title": "Design Sync",
        "messages": [{"role": "user", "content": "Hello <team>"}],
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/chat-export-studio
- Community: https://github.com/superai-fan
- License: MIT
