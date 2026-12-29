# System Prompt Caching Break-Even Modeler (`token-cache-roi`)

Bilingual FinOps tool for modeling LLM prompt-caching economics: exact break-even reuse counts per TTL window, Poisson-arrival TTL hit-rate estimates, and multi-endpoint caching rollout rankings.

系统提示词缓存盈亏平衡测算建模器：面向大模型上下文缓存计费（写入溢价与命中折扣），测算单次 TTL 窗口内回本所需的最小复用次数、不同请求频率下的命中率及多接口启用优先级。

## Tools / 工具列表

1. **`calculate_cache_breakeven`** (`求解缓存回本最小复用次数`): Calculates write cost, read cost, break-even reuse count (including the initial write), and savings at a given reuse count.
2. **`simulate_ttl_economics`** (`基于请求速率模拟 TTL 缓存经济性`): Models Poisson-style request arrivals within a TTL window (5m, 1h, custom) comparing sliding vs fixed TTL expiry, monthly spend, and net savings.
3. **`cache_sensitivity_grid`** (`生成命中率与写入溢价敏感性矩阵`): Sweeps reuse counts vs read-discount percentages to reveal profitable and loss-making caching zones.
4. **`rank_prompt_endpoints`** (`多接口缓存收益排序与准入判定`): Evaluates a list of API endpoints against minimum cacheable prefix thresholds, classifying each into `enable_caching`, `batch_or_longer_ttl`, or `skip_caching`.

## CLI Usage / 命令行用法

```bash
python -m src.token_cache_roi --list-tools
python -m src.token_cache_roi --tool calculate_cache_breakeven --args '{"prefix_tokens":8000,"input_price_per_1m":3.0,"write_multiplier":1.25,"read_multiplier":0.10,"expected_reuses_per_write":10}'
```

## Testing / 测试

```bash
python -m pytest -q
```
