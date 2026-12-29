# remote-backoff-qa

**Remote Retry Backoff & Storm Policy QA** / **远程重试退避策略与雪崩风险审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-backoff-qa`, category `远程与移动端`, mode `cloud_mcp`) for auditing service retry configs, jitter, idempotency safety, and multi-hop multiplicative retry amplification.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_retry_policies` | Audit retry configs for missing jitter, unsafe POST retries, high retry caps, and missing budgets. | 审计重试配置缺少抖动、非幂等重试、高重试上限与缺少预算问题。 |
| `compute_chain_amplification` | Compute multiplicative worst-case call amplification across a multi-hop service chain. | 计算多跳调用链最坏情况下的乘法重试放大倍数。 |
| `recommend_retry_budget` | Recommend safe retry cap, backoff window, and token-bucket budget ratio for a call chain. | 按调用链深度与可用性目标推荐安全重试次数与预算比例。 |
| `render_retry_report_md` | Export a Markdown retry-policy hygiene and storm-risk report. | 导出汇总重试审计与雪崩放大风险的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_backoff_qa --list-tools
python -m src.remote_backoff_qa --tool compute_chain_amplification --args '{"chain": [{"service": "gateway", "max_retries": 3}, {"service": "orders", "max_retries": 3}, {"service": "inventory", "max_retries": 2}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
