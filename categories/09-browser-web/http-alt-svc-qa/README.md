# HTTP Alt-Svc & HSTS Auditor (`superai-http-alt-svc-qa`)

Offline HTTP `Alt-Svc`, `Strict-Transport-Security` (HSTS), and TLS-upgrade response-header parser and validator.
离线解析并校验 HTTP `Alt-Svc`、HSTS（`Strict-Transport-Security`）与传输升级响应头。

## Features / 核心功能

- Parse `Strict-Transport-Security` directives (`max-age`, `includeSubDomains`, `preload`) and detect duplicates or malformed values.
- Evaluate HSTS preload-list eligibility (`max-age >= 31536000`, `includeSubDomains`, `preload`, HTTPS-only context).
- Parse RFC 7838 `Alt-Svc` header entries (e.g., `h3=":443"; ma=86400; persist=1`, `clear`) and validate protocol IDs, ports, and `ma` TTL bounds.
- Audit `Upgrade-Insecure-Requests` and `Expect-CT` deprecation notices.
- Produce a combined transport-header hardening score and recommended header values.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_hsts_header` | Parse `Strict-Transport-Security` directives, `max-age`, and syntax warnings. |
| `audit_hsts_preload` | Check HSTS preload-list eligibility and rollout-safety recommendations. |
| `parse_alt_svc_header` | Parse RFC 7838 `Alt-Svc` service advertisement entries and HTTP/3 parameters. |
| `audit_alt_svc_header` | Validate `Alt-Svc` protocols, ports, `ma` lifetime bounds, and `clear` usage. |
| `transport_headers_summary` | Run combined HSTS, Alt-Svc, and upgrade-header audits into a single score and report. |

## CLI Usage / 命令行用法

```bash
python -m src.http_alt_svc_qa --list-tools
python -m src.http_alt_svc_qa --tool audit_hsts_preload --args '{"hsts": "max-age=31536000; includeSubDomains; preload"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "transport_headers_summary",
    {
        "hsts": "max-age=31536000; includeSubDomains; preload",
        "alt_svc": 'h3=":443"; ma=86400',
    },
)
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
