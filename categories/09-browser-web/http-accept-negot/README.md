# HTTP Content Negotiation Solver (`superai-http-accept-negot`)

Offline RFC 9110 HTTP content-negotiation solver for `Accept`, `Accept-Language`, and `Accept-Encoding`.
离线求解 RFC 9110 HTTP `Accept`、`Accept-Language` 与 `Accept-Encoding` 内容协商与 `406` 诊断。

## Features / 核心功能

- Parse weighted header lists (`q=0.000..1.000`) and extra media-type parameters with validation warnings.
- Negotiate media types (`Accept`) respecting exact match > parameter match > `type/*` > `*/*` specificity rules.
- Negotiate locales (`Accept-Language`) with prefix/subtag fallback (`zh-Hans-CN` -> `zh-Hans` -> `zh`) and `*` wildcard support.
- Negotiate transfer encodings (`Accept-Encoding`) with `q=0` exclusion and implicit `identity` handling.
- Emit detailed `406 Not Acceptable` diagnostics showing why each server variant was rejected or ranked.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_accept_list` | Parse a weighted HTTP Accept-family header into sorted tokens, q-values, and syntax warnings. |
| `negotiate_media_type` | Match offered MIME types against an HTTP `Accept` header using RFC 9110 specificity rules. |
| `negotiate_language` | Match offered BCP 47 language tags against `Accept-Language` with prefix fallback. |
| `negotiate_encoding` | Match offered content encodings against `Accept-Encoding` with `q=0` exclusion handling. |
| `negotiate_all` | Run combined media-type, language, and encoding negotiation and emit a 200/406 decision. |

## CLI Usage / 命令行用法

```bash
python -m src.http_accept_negot --list-tools
python -m src.http_accept_negot --tool negotiate_media_type --args '{"header": "text/html, application/json;q=0.9, */*;q=0.1", "offered": ["application/json", "text/plain"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "negotiate_all",
    {
        "accept": "application/json, text/plain;q=0.5",
        "accept_language": "zh-CN, en;q=0.8",
        "accept_encoding": "br, gzip;q=0.8",
        "offered_media": ["application/json", "text/html"],
        "offered_languages": ["en-US", "zh"],
        "offered_encodings": ["gzip", "br"],
    },
)
assert res["ok"] is True
print(res["result"]["status_code"], res["result"]["selected"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
