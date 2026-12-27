# edge-cache-policy

**HTTP Cache-Control & CDN Header Planner / HTTP 缓存控制与边缘节点策略规划器**

Pure Python 3.12 stdlib plugin that parses and audits HTTP `Cache-Control`, `ETag`, `Vary`, and `stale-while-revalidate` headers across route sets. Flags contradictory directives, private-data/cookie shared-cache leaks, overly aggressive `immutable` rules, and `Vary: *` traps. Generates safe header presets and estimates edge cache hit ratios.

纯 Python 3.12 标准库插件：解析并审计路由级 HTTP `Cache-Control`、`ETag`、`Vary` 与 `stale-while-revalidate` 策略，检测矛盾指令、敏感响应/Cookie 公共缓存泄漏、误用 `immutable` 及 `Vary: *` 陷阱，同时输出推荐配置与边缘命中率估算。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `parse_cache_control` | Parse a `Cache-Control` header string into structured directives, numeric TTLs, and syntax warnings. / 将 `Cache-Control` 头解析为结构化指令、数值 TTL 与语法警告。 |
| `audit_route_cache_headers` | Audit route response headers for private-data leaks, directive conflicts, ETag, and Vary hygiene. / 审计路由响应头中的敏感串缓存风险、指令冲突、ETag 与 Vary 规范。 |
| `generate_cache_preset` | Generate recommended HTTP cache headers for common route archetypes (`hashed_static`, `html_doc`, `public_api`, `private_api`, `media`). / 为静态哈希资源、HTML 文档、公开/私有 API 与媒体资源生成推荐缓存头。 |
| `estimate_edge_hit_ratio` | Estimate theoretical edge cache hit ratio and origin RPS reduction for a route traffic mix. / 根据路由流量占比与 TTL 估算理论边缘命中率与回源 RPS 降幅。 |

## CLI Usage / 命令行用法

```bash
python -m src.edge_cache_policy --list-tools

python -m src.edge_cache_policy --tool audit_route_cache_headers --args '{"routes":[{"path":"/api/me","cache_control":"public, max-age=300","sets_cookie":true,"personalized":true}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
