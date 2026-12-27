# cdn-origin-shield

**Origin Shield, Cache-Key & Purge Planner / 边缘回源保护与缓存键清理规划器**

Pure Python 3.12 stdlib plugin that helps edge teams prevent cache fragmentation and origin storms: audits cache-key query-parameter cardinality bloat, analyzes surrogate-key purge fan-out blast radius, computes origin-shield fan-in reduction across regional PoPs, and builds safe batched purge plans.

纯 Python 3.12 标准库插件：帮助边缘计算团队预防缓存碎片化与回源风暴，支持缓存键查询参数基数膨胀分析、Surrogate-Key 标签刷新爆炸半径审计、多区域回源保护收敛比计算与分批刷新规划。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_cache_key_bloat` | Compute query-param cardinality explosion, flag tracking params in cache keys, and estimate hit gain after stripping. / 计算缓存键查询参数笛卡尔膨胀倍数，标记追踪参数并估算剔除后命中率收益。 |
| `analyze_purge_blast_radius` | Map surrogate keys to cached object sets to flag overly broad purge keys and compute fan-out ratios. / 分析 Surrogate-Key 与缓存对象映射，识别过宽刷新键并计算影响面。 |
| `model_origin_shield` | Compare direct-to-origin PoP miss load vs regional shield-tier fan-in and request collapse savings. / 对比边缘节点直连回源与增加区域 Shield 保护层后的回源并发降幅。 |
| `plan_batched_purge` | Group surrogate keys into rate-limited purge waves respecting API rate caps and priority ordering. / 按速率限制与优先级将待清理标签编排为安全的分批刷新波次。 |

## CLI Usage / 命令行用法

```bash
python -m src.cdn_origin_shield --list-tools

python -m src.cdn_origin_shield --tool model_origin_shield --args '{"edge_pops":24,"shield_regions":2,"origin_rps_per_pop":15.0,"shield_hit_ratio":0.65}'
```

## Testing / 测试

```bash
python -m pytest -q
```
