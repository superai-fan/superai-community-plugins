# Temporal AS-OF Stream Join (`superai-stream-join-asof`)

Pure-stdlib temporal AS-OF join engine aligning left and right event streams using `backward`, `forward`, or `nearest` matching within tolerance bounds.

纯标准库时序 AS-OF 事件流连接引擎，支持按主键与时间戳执行 `backward`、`forward` 与 `nearest` 容差对齐。

## Features / 功能特性

- **AS-OF Join Modes / 三种连接模式**: Supports `backward` (latest prior quote), `forward` (earliest future event), and `nearest` (closest timestamp) with optional `tolerance` and exact-match toggle.
- **Per-Key Grouping / 分键对齐**: Partitions both streams cleanly by optional join key so quotes only enrich matching symbols/entities.
- **Tolerance Curve Sweep / 容差曲线扫描**: Compares match rate and mean timestamp delta across candidate tolerances.
- **Staleness & Lag Profiler / 滞后画像**: Measures p50/p95/max join skew and highlights unmatched left records.
- **Join Audit / 连接审计**: Flags missing tolerances (unbounded stale joins), lookahead leakage in `forward`/`nearest` backtests, and unordered inputs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `asof_join` | Join two event streams by timestamp and key | 按时间戳与键对两条事件流执行 AS-OF 连接 |
| `sweep_tolerance` | Compare match rate and lag across tolerances | 对比不同容差下的匹配率与滞后 |
| `profile_join_lag` | Compute match-delta quantiles and unmatched stats | 计算连接时间差分布与未匹配统计 |
| `check_stream_order` | Check monotonic timestamps per key in both streams | 检查两条流按分键的时间戳单调性 |
| `audit_asof_config` | Audit lookahead leakage and stale-join risks | 审计未来函数泄露与陈旧连接风险 |

## CLI Usage / 命令行用法

```text
python -m src.stream_join_asof --list-tools
python -m src.stream_join_asof --tool asof_join --args '{"left":[{"ts":10,"key":"x"}],"right":[{"ts":8,"key":"x","price":5}],"direction":"backward"}'
```

## Python API Example / Python 调用示例

```python
from stream_join_asof import handle_tool

trades = [{"ts": 100, "key": "AAPL", "qty": 10}, {"ts": 115, "key": "AAPL", "qty": 5}]
quotes = [{"ts": 98, "key": "AAPL", "px": 182.1}, {"ts": 112, "key": "AAPL", "px": 182.4}]
print(handle_tool("asof_join", {"left": trades, "right": quotes, "key_field": "key", "direction": "backward", "tolerance": 10})["result"]["rows"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
