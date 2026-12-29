# Idempotent Usage Metering & Rollup Engine / 幂等用量计量事件聚合与封账引擎

`superai-usage-meter-agg` is a pure Python stdlib MCP plugin for deduplicating and rolling up metered usage events (`sum`, `max`, `unique_count`, `last`) across customers and metrics with idempotency keys, late-arrival grace windows, and hourly/daily summaries.

`superai-usage-meter-agg` 是一个纯 Python 标准库实现的 MCP 插件，用于执行幂等去重与多口径计量聚合（`sum`/`max`/`unique_count`/`last`），支持迟到事件水位过滤与小时/天级封账。

## Tools / 工具列表

1. **`aggregate_meter_events`** — Deduplicate events by `idempotency_key`, drop or quarantine events outside the late-arrival window, and compute `sum`, `max`, `unique_count`, or `last` rollups per `(customer_id, metric, window)`.
   - 按幂等键去重、识别迟到事件，并按客户/指标/时间窗输出聚合值。
2. **`detect_duplicate_and_late`** — Audit raw event streams for duplicate idempotency keys, missing fields, future timestamps, and late-arriving records past the watermark.
   - 审计原始计量流中的重复幂等键、缺失字段、未来时间与越界迟到事件。
3. **`rollup_period_summary`** — Roll hourly meter buckets into daily or monthly billable customer totals for invoice ingestion.
   - 将小时级计量桶归并为日级或月度可开票客户汇总。
4. **`close_billing_window`** — Validate a billing window against open late-arrival risk and emit a seal-ready digest (with deterministic SHA-256 checksum).
   - 校验账期封闭就绪度并生成带 SHA-256 校验和的封账摘要。

## CLI Usage / 命令行用法

```bash
python -m src.usage_meter_agg --list-tools

python -m src.usage_meter_agg --tool aggregate_meter_events --args '{"events":[{"idempotency_key":"k1","customer_id":"c1","metric":"tokens","value":500,"timestamp":"2026-12-01T10:05:00Z"},{"idempotency_key":"k1","customer_id":"c1","metric":"tokens","value":500,"timestamp":"2026-12-01T10:05:00Z"}],"aggregation":"sum","granularity":"hour"}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided metering event lists.
