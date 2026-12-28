# API Over-Quota Spike & Attribution Auditor / API 超额突发消费与归因审计器

`superai-quota-burst-audit` is a pure Python stdlib MCP plugin for detecting API quota breach episodes, attributing excess tokens/cost across callers, routes, and retry storms, and recommending safe burst-cap thresholds.

`superai-quota-burst-audit` 是一个纯 Python 标准库实现的 MCP 插件，用于检测 API 配额超额突发事件、按调用方/路由/重试风暴归因超额消费，并给出安全的突发限额配置建议。

## Tools / 工具列表

1. **`detect_breach_episodes`** — Group consecutive over-quota minute/hour buckets into discrete breach episodes with peak ratio, duration, and excess units/USD.
   - 将连续超额时间桶聚合为突发事件段，输出持续时长、峰值倍率和超额成本。
2. **`attribute_spike_causes`** — Attribute usage inside breach windows across callers, routes, and retry-amplified traffic, highlighting dominant contributors.
   - 按调用方、接口路由与重试放大比对突发窗口内的超额消耗进行根因归因。
3. **`recommend_burst_caps`** — Derive protective sustained and burst caps from baseline vs. peak quantiles (p95/p99) per caller or globally.
   - 根据基线与峰值分位（P95/P99）为全局或单个调用方推荐稳态与突发限额。
4. **`generate_burst_audit_report`** — Execute episode detection, caller/route attribution, and cap recommendations in a single consolidated call.
   - 一键输出突发事件检测、归因排行与限额建议综合报告。

## CLI Usage / 命令行用法

```bash
python -m src.quota_burst_audit --list-tools

python -m src.quota_burst_audit --tool detect_breach_episodes --args '{"buckets":[{"bucket":"2026-12-01T10:00","units":80},{"bucket":"2026-12-01T10:01","units":180},{"bucket":"2026-12-01T10:02","units":160},{"bucket":"2026-12-01T10:03","units":70}],"quota_limit":100}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided usage bucket logs.
