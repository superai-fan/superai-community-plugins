# pwa-offline-graph

**Service-Worker Route Strategy Graph Auditor / PWA 离线缓存路由策略图审计器**

Pure Python 3.12 stdlib plugin that audits declarative Service Worker caching route graphs: checks `cache_first`, `network_first`, `stale_while_revalidate`, `network_only`, and `cache_only` rules for auth/mutation cache-leak risks, shadowed prefix matchers, missing offline fallbacks, and precache budget bloat. Simulates route matching and renders Mermaid diagrams.

纯 Python 3.12 标准库插件：审计声明式 Service Worker 路由缓存策略图，检查鉴权/写接口误缓存泄漏、前缀遮蔽、离线兜底缺失与预缓存体积预算，并支持路由模拟匹配与 Mermaid 拓扑图输出。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_sw_routes` | Validate SW route strategies, mutation/auth safety, fallback coverage, and shadowed rules. / 校验 SW 路由策略、写请求与鉴权安全、兜底覆盖及规则遮蔽。 |
| `audit_precache_budget` | Analyze precache manifest asset sizes against total/per-file budgets and identify bloat candidates. / 审计预缓存清单资产体积并定位超额膨胀资源。 |
| `simulate_sw_match` | Match a candidate URL path and HTTP method against ordered SW route rules. / 模拟指定路径与 HTTP 方法命中哪条 SW 缓存策略规则。 |
| `render_sw_mermaid` | Export a Mermaid `flowchart LR` diagram mapping route matchers to strategies and caches. / 输出 Mermaid `flowchart LR` 图表展示路由匹配器与策略/缓存节点映射。 |

## CLI Usage / 命令行用法

```bash
python -m src.pwa_offline_graph --list-tools

python -m src.pwa_offline_graph --tool audit_sw_routes --args '{"routes":[{"name":"auth","pattern":"/api/auth/*","methods":["POST"],"strategy":"network_only"},{"name":"assets","pattern":"/assets/*","strategy":"cache_first","cache_name":"static-v1"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
