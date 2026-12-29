# Streaming Chunk Overhead & Output Modeler (`token-stream-cost`)

Bilingual FinOps tool for modeling LLM streaming output-token distributions, p95/p99 tail cost exposure, SSE chunk framing overhead, TTFT vs full-generation time budgets, and client-abort savings.

流式输出长度分布与长尾成本建模器：面向大模型流式接口，对比均值与长尾（P95/P99）令牌费用，量化 SSE 分帧流量开销、首字延迟占比以及客户端提前中断可节省的算力与费用。

## Tools / 工具列表

1. **`model_lognormal_output_cost`** (`建模对数正态输出分布与长尾成本`): Derives p50/p90/p95/p99 output lengths and costs from median and dispersion `sigma`, quantifying tail-cost amplification above the median.
2. **`analyze_empirical_stream_logs`** (`分析真实流式输出日志分位与开销`): Computes output quantiles, mean-vs-median skew, SSE wire-byte overhead (JSON chunk framing), and total spend from observed request records.
3. **`estimate_abort_refund_savings`** (`测算提前中止流式生成的省费收益`): Estimates output tokens and dollars avoided when users cancel or stop-sequence truncate streams early (accounting for in-flight lag tokens).
4. **`simulate_max_token_cap`** (`模拟 max_tokens 上限截断效果`): Evaluates candidate `max_tokens` caps over an observed output list showing dollars saved, truncation rate, and p95 impact.

## CLI Usage / 命令行用法

```bash
python -m src.token_stream_cost --list-tools
python -m src.token_stream_cost --tool model_lognormal_output_cost --args '{"monthly_requests":100000,"median_output_tokens":350,"sigma":0.75,"output_price_per_1m":15.0}'
```

## Testing / 测试

```bash
python -m pytest -q
```
