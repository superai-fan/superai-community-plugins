# HTTP Redirect Chain Simulator / HTTP 重定向链模拟器

Pure-Python 3.12 stdlib offline HTTP redirect chain simulator, rule auditor, and chain flattener.
纯 Python 3.12 标准库离线 HTTP 重定向链模拟、规则审计与链扁平化插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Hop-by-Hop Tracing**: Simulates exact, prefix, and regex redirect rules across `301`, `302`, `303`, `307`, and `308`, resolving relative targets and tracking query preservation and method changes.
  **逐跳追踪**：模拟精确、前缀与正则重定向规则，覆盖 `301`/`302`/`303`/`307`/`308`，解析相对目标并追踪查询参数与请求方法变化。
- **Loop & Anomaly Detection**: Detects redirect loops, chains exceeding hop limits, HTTPS-to-HTTP downgrades, and dropped query parameters.
  **环路与异常检测**：识别重定向环路、超长跳转链、HTTPS 到 HTTP 协议降级以及查询参数丢失。
- **Rule Auditing & Flattening**: Finds duplicate, shadowed, self-looping, or invalid regex rules and collapses multi-hop chains directly to their final target.
  **规则审计与扁平化**：检测重复、被遮蔽、自环及无效正则规则，并将多跳重定向链折叠为单跳。
- **Status Code Matrix**: Explains method preservation, cacheability, and SEO semantics across redirect status codes.
  **状态码语义说明**：解释各重定向状态码对请求方法、缓存与 SEO 权重传递的影响。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `trace_redirect` | Trace a single URL through a redirect rule list. |
| `batch_trace_redirects` | Batch-test multiple URLs and summarize loop/downgrade/hop metrics. |
| `audit_redirect_rules` | Audit rules for duplicates, shadowing, self-loops, downgrades, and invalid regexes. |
| `flatten_redirect_rules` | Collapse multi-hop redirect chains into direct single-hop rules. |
| `explain_status_behavior` | Explain HTTP 301/302/303/307/308 semantics for a given HTTP method. |

## CLI Usage / 命令行用法

```bash
python -m src.redirect_chain_sim --list-tools
python -m src.redirect_chain_sim --tool explain_status_behavior --args '{"status": 308, "method": "POST"}'
```

## Python API Example / Python 调用示例

```python
from src.redirect_chain_sim import handle_tool

out = handle_tool("trace_redirect", {"url": "https://example.com/old", "rules": [{"from": "/old", "to": "/new", "status": 301}]})
print(out["ok"], out["result"]["final_url"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
