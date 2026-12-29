# HTTP Sec-Fetch Policy Simulator (`superai-http-sec-fetch`)

Offline W3C Fetch Metadata (`Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`, `Sec-Fetch-User`) resource-isolation policy simulator and rule generator.
离线模拟 W3C `Sec-Fetch-*` 元数据资源隔离策略，批量校验跨站请求并生成放行/拦截规则。

## Features / 核心功能

- Evaluate incoming request metadata headers (`Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`, `Sec-Fetch-User`) using strict or same-site isolation profiles.
- Support explicit route allowlists (e.g., public OAuth callbacks or embeddable widgets).
- Batch-test request matrices and flag false positives or unexpected cross-site allows.
- Audit `Vary` response headers for missing `Sec-Fetch-*` coupling.
- Generate declarative allow/deny pseudocode or Python middleware rule snippets.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `evaluate_sec_fetch` | Evaluate one HTTP request's `Sec-Fetch-*` headers against a resource-isolation policy. |
| `simulate_sec_fetch_matrix` | Batch-evaluate multiple request test cases against a policy and check expectations. |
| `audit_sec_fetch_vary` | Verify that cached endpoints include `Sec-Fetch-*` tokens in the HTTP `Vary` header. |
| `generate_isolation_policy` | Generate declarative allow/deny isolation rules for strict, balanced, or public-GET profiles. |
| `sec_fetch_summary` | Combine policy evaluation, matrix check, and `Vary` audit into a concise security summary. |

## CLI Usage / 命令行用法

```bash
python -m src.http_sec_fetch --list-tools
python -m src.http_sec_fetch --tool evaluate_sec_fetch --args '{"headers": {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}, "method": "POST"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_sec_fetch",
    {
        "method": "GET",
        "path": "/dashboard",
        "headers": {
            "Sec-Fetch-Site": "cross-site",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Dest": "document",
        },
    },
)
assert res["ok"] is True
print(res["result"]["decision"], res["result"]["reason"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
