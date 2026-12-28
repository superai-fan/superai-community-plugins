# offline-cache-lru

**Mobile LRU/LFU/S3-FIFO Cache Simulator** / **移动端离线缓存淘汰策略命中率模拟器**

Pure Python 3.12 stdlib plugin (`superai-offline-cache-lru`, category `远程与移动端`, mode `hybrid`) for replaying mobile offline cache access traces across LRU, LFU, FIFO, and S3-FIFO eviction policies under byte-size caps.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_cache_policy` | Replay an access trace under `lru`, `lfu`, `fifo`, or `s3_fifo` with byte-capacity enforcement. | 在字节容量限制下模拟 LRU/LFU/FIFO/S3-FIFO 策略并输出命中指标。 |
| `compare_cache_policies` | Benchmark all four eviction policies on the same trace and recommend the best fit. | 对比四种淘汰策略在同一轨迹下的命中率与字节命中率。 |
| `sweep_cache_capacity` | Evaluate a policy across multiple byte capacities to locate the diminishing-returns knee. | 扫描多档缓存容量输出命中率曲线与边际拐点。 |
| `profile_access_trace` | Summarize working-set size, hot-key concentration, and one-hit-wonder ratio. | 画像访问轨迹的工作集大小、热点集中度与单次访问比例。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_cache_lru --list-tools
python -m src.offline_cache_lru --tool compare_cache_policies --args '{"trace": [{"key": "a", "bytes": 10}, {"key": "b", "bytes": 10}, {"key": "a", "bytes": 10}], "capacity_bytes": 20}'
```

## Testing / 测试

```bash
python -m pytest -q
```
