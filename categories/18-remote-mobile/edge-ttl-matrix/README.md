# edge-ttl-matrix

**Multi-Tier Browser/CDN/Origin TTL Matrix** / **浏览器边缘源站三级缓存 TTL 矩阵规划器**

Pure Python 3.12 stdlib plugin (`superai-edge-ttl-matrix`, category `远程与移动端`, mode `cloud_mcp`) for auditing browser, edge, and origin cache TTL hierarchies, computing worst-case propagation windows, and generating `Cache-Control` / `Vary` header matrices.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_tier_hierarchy` | Audit routes for inverted browser>edge TTLs, auth caching leaks, missing jitter, and propagation caps. | 审计三级缓存倒挂、鉴权误缓存、缺少抖动及传播时长超限风险。 |
| `compute_propagation_bounds` | Calculate worst-case invalidation propagation delay and origin-shielding ratios. | 计算最坏失效传播延迟与各层回源屏蔽比例。 |
| `generate_cache_headers` | Generate standard `Cache-Control`, `Edge-Cache-Control`, and `Vary` headers. | 生成标准 `Cache-Control`、`Edge-Cache-Control` 与 `Vary` 响应头。 |
| `render_ttl_matrix_md` | Render a Markdown 3-tier cache TTL matrix with propagation budgets. | 输出 Markdown 三级缓存 TTL 矩阵与传播预算表。 |

## CLI Usage / 命令行用法

```bash
python -m src.edge_ttl_matrix --list-tools
python -m src.edge_ttl_matrix --tool generate_cache_headers --args '{"routes": [{"route": "/assets/*", "browser_ttl_s": 300, "edge_ttl_s": 3600, "origin_ttl_s": 86400, "swr_s": 600, "has_jitter": true}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
