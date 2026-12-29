# Retry-After & Rate-Limit Header Parser / Retry-After 与限流响应头解析规划器

`superai-webhook-retry-hdr` is a pure Python 3.12 stdlib MCP plugin that parses `Retry-After` (delta-seconds and HTTP-date), IETF `RateLimit-*`, and legacy `X-RateLimit-*` HTTP headers into safe retry backoff schedules and burst pacing budgets.

`superai-webhook-retry-hdr` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于解析 `Retry-After`、`RateLimit-*` 与 `X-RateLimit-*` 响应头并规划安全重试与限流配额节奏。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_retry_after` | Parses a `Retry-After` header (integer seconds or RFC 7231 HTTP-date) relative to a reference time. |
| `parse_ratelimit_headers` | Normalizes standard `RateLimit-*` and `X-RateLimit-*` headers into remaining quota and reset window. |
| `plan_retry_schedule` | Produces a bounded retry delay schedule honoring server `Retry-After` plus exponential backoff with jitter. |
| `compute_burst_budget` | Computes sustainable delivery rate (events/sec) and safe burst window from parsed rate-limit headers. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_retry_hdr --list-tools
python -m src.webhook_retry_hdr --tool parse_ratelimit_headers --args '{"headers":{"X-RateLimit-Limit":"120","X-RateLimit-Remaining":"12","X-RateLimit-Reset":"30"}}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`datetime`, `email.utils`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
