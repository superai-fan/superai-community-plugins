# offline-storage-qa

**Client LocalStorage/IndexedDB Quota Planner / 客户端离线存储配额与淘汰策略规划器**

Pure Python 3.12 stdlib plugin that audits client-side offline storage budgets (`localstorage`, `sessionstorage`, `indexeddb`, `cache_api`, `sqlite_mobile`), simulates `lru`, `lfu`, and `ttl` eviction traces, validates schema-version migration chains for gaps and rollback hints, and builds quota-exceeded recovery plans.

纯 Python 3.12 标准库插件：审计客户端离线存储配额（`localstorage`、`indexeddb`、`cache_api`、`sqlite_mobile`），仿真 `lru`/`lfu`/`ttl` 淘汰命中率，检查 Schema 版本迁移链连续性并生成超额降级恢复预案。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_storage_quota` | Audit estimated store footprint (including UTF-16/index overhead) against browser/mobile quota caps. / 审计离线存储占用（含编码与索引开销）相对配额上限的余量与风险。 |
| `simulate_eviction_policy` | Simulate `lru`, `lfu`, or `ttl` eviction over an access/write trace reporting hit ratio and evictions. / 仿真 `lru`/`lfu`/`ttl` 淘汰策略在访问轨迹上的命中率与淘汰量。 |
| `validate_schema_migrations` | Validate version migration continuity (`1->2->3`), duplicates, target version reachability, and fallbacks. / 校验版本迁移链连续性、重复步长、目标版本可达性与回退策略。 |
| `plan_quota_recovery` | Generate prioritized eviction/compression recovery steps when a store approaches or exceeds quota. / 当离线存储接近或超出配额时生成按优先级排序的清理恢复方案。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_storage_qa --list-tools

python -m src.offline_storage_qa --tool audit_storage_quota --args '{"engine":"localstorage","stores":[{"name":"prefs","bytes":120000},{"name":"cache","bytes":5500000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
