# HTTP Cache & CDN Advisor / HTTP 缓存与 CDN 策略顾问

Pure-Python 3.12 stdlib HTTP caching header parser, freshness simulator, policy auditor, and header advisor.
纯 Python 3.12 标准库 HTTP 缓存响应头解析、新鲜度模拟、策略审计与优化建议插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 9111 Header Parsing**: Parses `Cache-Control` directives, `Expires`, `ETag` (weak vs strong), `Last-Modified`, `Vary`, `Age`, and `Date`.
  **RFC 9111 响应头解析**：解析 `Cache-Control`、`Expires`、`ETag`（强/弱）、`Last-Modified`、`Vary`、`Age` 与 `Date`。
- **Browser vs CDN Freshness**: Computes effective TTL, remaining lifetime, stale-while-revalidate window, and state separately for private browser and shared CDN caches.
  **浏览器与 CDN 新鲜度计算**：分别计算私有缓存与共享 CDN 的有效 TTL、剩余时间、SWR 窗口及缓存状态。
- **Policy Audit**: Flags `public` responses carrying `Set-Cookie`, `Vary: *`, `Vary: User-Agent`, contradictory directives, `private` + `s-maxage`, weak/missing validators, and expired headers.
  **策略风险审计**：检测 `public` 携带 `Set-Cookie`、`Vary: *`、冲突指令、`private` 混用 `s-maxage` 与缺失校验器等隐患。
- **Replay Simulation & Profiles**: Simulates HIT / REVALIDATED_304 / MISS / BYPASS timelines and recommends tuned headers per resource profile.
  **请求回放与推荐配置**：模拟命中/协商缓存/回源比例，并按资源类型生成推荐缓存响应头。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_cache_headers` | Parse HTTP caching headers into normalized structured fields. |
| `compute_freshness` | Compute browser and CDN freshness lifetime, TTL, and state. |
| `audit_cache_policy` | Audit caching headers for security, CDN efficiency, and directive conflicts. |
| `simulate_cache_requests` | Replay a request sequence and measure HIT / 304 / MISS / BYPASS stats. |
| `recommend_cache_header` | Recommend optimal `Cache-Control`, `Vary`, and validator strategy by profile. |

## CLI Usage / 命令行用法

```bash
python -m src.http_cache_advisor --list-tools
python -m src.http_cache_advisor --tool recommend_cache_header --args '{"profile": "hashed_static"}'
```

## Python API Example / Python 调用示例

```python
from src.http_cache_advisor import handle_tool

out = handle_tool("compute_freshness", {"headers": {"Cache-Control": "public, max-age=60, s-maxage=3600", "Age": "120"}})
print(out["ok"], out["result"]["cdn"]["state"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
