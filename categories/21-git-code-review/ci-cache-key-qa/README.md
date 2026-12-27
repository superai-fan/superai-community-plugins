# ci-cache-key-qa — CI Dependency Cache Key & Hit-Rate Audit / CI 依赖缓存键设计与命中率审计器

Pure Python 3.12 stdlib MCP plugin that audits declarative CI cache step configs for missing lockfile hashes, overly volatile commit-SHA/timestamp keys, missing `restore_keys` fallbacks, cross-OS collisions, and hit-rate waste.

纯 Python 3.12 标准库实现的 MCP 插件，用于审计 CI 缓存步骤配置中的缺失锁文件哈希、易失效 SHA/时间戳缓存键、缺失回退前缀、跨平台碰撞及命中率浪费问题。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_cache_keys` | Check cache step specs for lockfile hashing, volatility, OS/runtime scoping, and fallbacks | 检查缓存键的锁文件哈希、易失效变量、系统维度隔离与回退键 |
| `analyze_cache_hit_rates` | Compute exact/partial/miss ratios and estimated CI time wasted per cache pool | 统计精确命中/部分命中/未命中率及浪费耗时 |
| `suggest_cache_key` | Generate a safe portable cache key and `restore_keys` template for an ecosystem | 按生态（Python/Node/Go/Rust）生成规范缓存键模板 |
| `render_cache_audit_report` | Render a Markdown CI cache key quality and hit-rate report | 生成包含问题明细、命中率与推荐模板的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.ci_cache_key_qa --list-tools
python -m src.ci_cache_key_qa --tool suggest_cache_key --args '{"ecosystem":"python","os_matrix":true}'
```
