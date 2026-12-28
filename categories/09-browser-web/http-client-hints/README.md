# HTTP Client Hints Privacy Auditor (`superai-http-client-hints`)

Offline HTTP Client Hints (`Accept-CH`, `Critical-CH`, `Sec-CH-UA*`) privacy-entropy, negotiation, and caching validator.
离线审计 HTTP `Accept-CH`、`Critical-CH` 与 `Sec-CH-UA*` 响应头的隐私熵值、协商完整性与缓存耦合。

## Features / 核心功能

- Parse `Accept-CH` and `Critical-CH` hint lists and classify low-entropy vs high-entropy fingerprinting hints.
- Flag `Critical-CH` entries that are missing from `Accept-CH` or contain high-entropy hints causing extra round-trip restarts.
- Check `Vary` alignment so CDN caches key responses by every negotiated hint header.
- Flag legacy/deprecated hints (`Viewport-Width`, `Width`, `DPR`, `Device-Memory` without `Sec-CH-` prefix).
- Estimate total entropy bits exposed per request and emit a privacy-friendly header plan.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_client_hints` | Parse `Accept-CH`, `Critical-CH`, and `Vary` headers into normalized hint lists. |
| `audit_hint_entropy` | Score privacy fingerprinting entropy across requested Client Hints tokens. |
| `audit_critical_ch` | Validate `Critical-CH` subset rules, retry-round-trip risk, and `Vary` alignment. |
| `list_hint_catalog` | Return built-in entropy ratings and replacement notes for standard Client Hints. |
| `client_hints_summary` | Run combined entropy, `Critical-CH`, HTTPS, and cache-coupling audits into one report. |

## CLI Usage / 命令行用法

```bash
python -m src.http_client_hints --list-tools
python -m src.http_client_hints --tool client_hints_summary --args '{"accept_ch": "Sec-CH-UA-Mobile, Sec-CH-Prefers-Color-Scheme", "critical_ch": "Sec-CH-Prefers-Color-Scheme", "vary": "Sec-CH-UA-Mobile, Sec-CH-Prefers-Color-Scheme"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "client_hints_summary",
    {
        "accept_ch": "Sec-CH-UA-Mobile, Sec-CH-UA-Full-Version-List, Sec-CH-UA-Model",
        "vary": "Sec-CH-UA-Mobile",
    },
)
assert res["ok"] is True
print(res["result"]["entropy"]["total_entropy_bits"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
