# mobile-cache-ttl

**Mobile API Cache-Freshness & Stale QA** / **移动端接口缓存保鲜与弱网兜底规划器**

Pure Python 3.12 stdlib plugin (`superai-mobile-cache-ttl`, category `远程与移动端`, mode `cloud_mcp`) for auditing mobile API endpoint cache TTLs, SWR windows, PII caching safety, offline fallback readiness, and cellular bandwidth savings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_cache_policies` | Flag unsafe caching on mutations/PII, stale-prone TTLs, and missing SWR or offline flags. | 检查写接口与隐私数据误缓存、过高 TTL、缺少 SWR 及离线兜底风险。 |
| `estimate_cellular_savings` | Estimate hit ratio and daily cellular MB saved per endpoint. | 估算各接口缓存命中率与每日可节省的蜂窝流量（MB）。 |
| `build_cache_header_plan` | Emit HTTP `Cache-Control` headers and mobile client caching policy JSON. | 生成标准 `Cache-Control` 响应头及移动端本地缓存配置。 |
| `simulate_stale_exposure` | Compute worst-case staleness windows and stale-read probability by update rate. | 按数据变更频率计算最坏陈旧窗口与陈旧读取概率。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_cache_ttl --list-tools
python -m src.mobile_cache_ttl --tool build_cache_header_plan --args '{"endpoints": [{"endpoint": "/v1/catalog", "method": "GET", "volatility": "low", "ttl_s": 3600, "swr_s": 600, "offline_ok": true}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
