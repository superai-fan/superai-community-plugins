# Zero-Downtime Webhook Secret Rotation Sim / 零停机 Webhook 密钥轮转窗口模拟器

`superai-webhook-hmac-rot` is a pure Python 3.12 stdlib MCP plugin that simulates dual-active HMAC-SHA256 webhook secret rotation windows across overlapping consumer rollouts. It verifies accept/reject transitions offline using `hmac.compare_digest`, flags cutover gaps before retiring legacy keys, and emits step-by-step rotation runbooks.

`superai-webhook-hmac-rot` 是一个零依赖、纯 Python 3.12 标准库的 MCP 插件，用于在离线环境下模拟双活 HMAC-SHA256 Webhook 密钥轮转窗口，审计消费端升级时序与验签状态转移，并生成零停机割接检查清单。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `sign_webhook_probe` | Computes timestamped HMAC-SHA256 signatures and verifies against an active keyring. |
| `simulate_rotation_window` | Simulates phased producer/consumer rollout schedules and detects rejected deliveries or unsafe overlap windows. |
| `audit_cutover_readiness` | Scores whether a legacy signing key can be safely retired based on overlap buffer, consumer rollout completion, and clock-skew tolerance. |
| `generate_rotation_runbook` | Renders a Markdown checklist and timeline for zero-downtime webhook key rotation and rollback. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_hmac_rot --list-tools
python -m src.webhook_hmac_rot --tool sign_webhook_probe --args '{"payload":"{\"event\":\"ping\"}","timestamp":1760000000,"active_keys":[{"key_id":"v1","secret":"demo-alpha-2026","state":"active"}]}'
python -m src.webhook_hmac_rot --tool simulate_rotation_window --args '{"start_epoch":1760000000,"overlap_minutes":60,"producer_switch_minute":30,"consumers":[{"name":"billing","dual_accept_minute":10,"retire_old_minute":90}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`hmac`, `hashlib`, `json`, `argparse`, `datetime`).
- Zero network calls, zero file writes, zero external dependencies.
- Uses RFC 2606 example domains only (`https://hooks.example.org`).
