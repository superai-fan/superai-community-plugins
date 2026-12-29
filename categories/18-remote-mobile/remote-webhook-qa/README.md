# remote-webhook-qa

**Webhook Endpoint Hygiene & Timeout Matrix** / **Webhook 端点超时幂等与安全规范审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-webhook-qa`, category `远程与移动端`, mode `cloud_mcp`) for auditing declarative webhook endpoints, timeout/retry envelopes, and event subscription coverage.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_webhook_endpoints` | Audit HTTPS, TLS version, signature flags, idempotency headers, timeouts, and retry caps. | 审计 HTTPS、TLS 下限、签名开关、幂等头、超时上限与重试次数。 |
| `build_timeout_matrix` | Compute worst-case total delivery duration across retries and exponential backoff. | 计算含重试与指数退避在内的端点最坏投递耗时矩阵。 |
| `check_event_subscriptions` | Audit event coverage, duplicate fan-out, and overly broad wildcard subscriptions. | 检查事件覆盖缺失、重复订阅扇出及通配符过宽风险。 |
| `render_webhook_report` | Emit a consolidated Markdown audit and timeout matrix report. | 生成汇总审计结论与超时矩阵的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_webhook_qa --list-tools
python -m src.remote_webhook_qa --tool audit_webhook_endpoints --args '{"endpoints": [{"id": "orders", "url": "https://hooks.example.test/orders", "timeout_ms": 3000, "verify_signature": true, "idempotency_header": "X-Event-Id", "events": ["order.paid"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
