# Webhook Dead-Letter Failure Clusterer (`superai-webhook-dlq-triage`)

Pure Python 3.12 standard-library forensics tool for webhook dead-letter queues. Clusters failures by RFC 2606 endpoint host, HTTP status code, and normalized error signature, separating transient retries from permanent poison payloads.

基于 Python 3.12 纯标准库的 Webhook 死信错误聚类与根因归因器，按目标主机、状态码与归一化错误指纹聚合死信记录，自动区分瞬时抖动与毒丸消息并生成分诊报告。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_failure_kind` | Classify an HTTP status and error message into retryable, rate-limit, auth, or poison | 将 HTTP 状态码与错误信息归类为瞬时重试、限流、鉴权或毒丸 |
| `cluster_dlq_failures` | Cluster DLQ records by endpoint host, status code, and normalized error fingerprint | 按主机、状态码与归一化错误指纹聚类死信故障记录 |
| `rank_failing_endpoints` | Rank failing endpoint hosts by volume, poison ratio, and transient share | 按失败总量、毒丸占比与瞬时故障率排序异常目标主机 |
| `build_triage_report` | Render a prioritized Markdown triage report with concrete remediation actions | 生成带优先级与修复动作建议的 Markdown 死信分诊报告 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_dlq_triage --list-tools

python -m src.webhook_dlq_triage --tool classify_failure_kind --args '{"status_code":503,"error_body":"upstream timeout after 5s"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
