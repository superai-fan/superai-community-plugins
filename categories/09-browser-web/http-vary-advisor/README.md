# HTTP Vary Header Advisor (`superai-http-vary-advisor`)

Offline HTTP `Vary` header and CDN cache-key explosion auditor for SuperAI and MCP workflows.
离线审计 HTTP `Vary` 响应头与 CDN 缓存键膨胀风险，零网络依赖、纯标准库实现。

## Features / 核心功能

- Parse and normalize single or multiple `Vary` header values (deduplicating case-insensitively and sorting tokens).
- Flag high-cardinality and cache-busting tokens (`*`, `User-Agent`, `Cookie`, `Authorization`, `Referer`, `X-Forwarded-For`, `Accept-Language`).
- Estimate multiplicative cache-key variant cardinality using realistic or custom per-header bucket counts.
- Compare origin `Vary` headers against `Cache-Control` directives (e.g., `public`/`s-maxage` paired with `Vary: *`).
- Recommend normalized edge `Vary` headers and CDN rewrite strategies.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_vary_header` | Parse, lowercase, and deduplicate one or more HTTP `Vary` header lines. |
| `audit_vary_header` | Audit `Vary` tokens plus optional `Cache-Control` for cache-key blowup and conflicts. |
| `estimate_cache_key_space` | Estimate multiplicative cache-variant cardinality and hit-ratio pressure across `Vary` headers. |
| `suggest_normalized_vary` | Strip or bucket high-cardinality `Vary` headers into a CDN-friendly normalized header value. |
| `vary_advisor_summary` | Combine audit score, cardinality estimate, and normalized edge recommendations into one report. |

## CLI Usage / 命令行用法

```bash
python -m src.http_vary_advisor --list-tools
python -m src.http_vary_advisor --tool audit_vary_header --args '{"vary": "Accept-Encoding, User-Agent, Cookie"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "vary_advisor_summary",
    {"vary": "Accept-Encoding, User-Agent, Origin", "cache_control": "public, max-age=3600"},
)
assert res["ok"] is True
print(res["result"]["audit"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
