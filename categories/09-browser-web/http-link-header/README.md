# HTTP Link Header Toolkit / HTTP Link 响应头工具集

Pure-Python 3.12 stdlib RFC 8288 HTTP `Link` header parser, validator, filter, and builder.
纯 Python 3.12 标准库 RFC 8288 HTTP `Link` 响应头解析、校验、筛选与构建插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 8288 Parsing**: Safely handles quoted strings containing commas or semicolons, multi-rel values, flag params (`crossorigin`), and params (`as`, `type`, `title`, `hreflang`, `media`).
  **RFC 8288 精准解析**：安全处理引号内的逗号与分号、多关系值及无值参数（如 `crossorigin`）。
- **Semantic Validation**: Checks malformed URI references, missing `rel`, duplicate singletons (`canonical`, `next`, `prev`), `preload` missing `as`, font preload missing `crossorigin`, and non-standard relation notices.
  **语义校验**：检查畸形 URI、缺失 `rel`、重复单例关系、`preload` 缺失 `as` 及字体预加载缺失 `crossorigin`。
- **Builder & HTML Bridge**: Formats structured link specs into canonical RFC 8288 `Link` headers or equivalent HTML `<link>` tags.
  **双向构建与转换**：将结构化链接规范格式化为规范 `Link` 响应头或等价 HTML `<link>` 标签。
- **Relation Filtering**: Quickly extracts links matching specific `rel` values (e.g., pagination `next`/`prev`, `canonical`, `preload`).
  **关系筛选**：按 `rel` 快速提取目标链接集合。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_link_header` | Parse an RFC 8288 `Link` header string into structured entries and parameters. |
| `validate_link_header` | Validate syntax, `rel` uniqueness, `preload` rules, and URI format. |
| `build_link_header` | Format structured link entries into a clean RFC 8288 `Link` header. |
| `filter_links_by_rel` | Filter parsed links matching one or more target relation types. |
| `to_html_link_tags` | Convert an HTTP `Link` header string into HTML `<link>` tags. |

## CLI Usage / 命令行用法

```bash
python -m src.http_link_header --list-tools
python -m src.http_link_header --tool parse_link_header --args '{"header": "<https://example.com/p2>; rel=\"next\", <https://example.com/p1>; rel=\"canonical\""}'
```

## Python API Example / Python 调用示例

```python
from src.http_link_header import handle_tool

out = handle_tool("build_link_header", {"entries": [{"uri": "https://example.com/p2", "rel": "next"}]})
print(out["ok"], out["result"]["header"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
