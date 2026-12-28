# Privacy IP Log Anonymizer / 日志 IP 隐私脱敏与分桶器

Pure-Python 3.12 stdlib IPv4/IPv6 log anonymization, subnet-consistent HMAC pseudonymization, CIDR bucketing, and zero-leak verification powered by `ipaddress`.
纯 Python 3.12 标准库 IPv4/IPv6 日志隐私脱敏工具，支持前缀截断、子网一致 HMAC 假名化、CIDR 聚合统计与脱敏后零泄漏复核，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Prefix Truncation & Redaction**: Zeroes IPv4/IPv6 host bits to configurable prefix lengths or replaces addresses with canonical type tags.
  **前缀截断与掩码**：按配置前缀长度清零主机位或替换为占位符。
- **Keyed Subnet-Consistent Pseudonymization**: Uses caller-supplied HMAC-SHA-256 salt keys to produce stable, reversible-free pseudonymous tokens that preserve subnet grouping.
  **子网一致假名化**：通过 HMAC-SHA-256 生成稳定不可逆假名标识。
- **CIDR Analytics Bucketing**: Aggregates log occurrences into prefix buckets with hit counts and top-N shares without storing raw client addresses.
  **CIDR 分析分桶**：按网段统计频次，兼顾分析价值与隐私合规。
- **Zero-Leak Verification**: Scans processed logs against source addresses to verify no original IP string remains exposed.
  **零泄漏核验**：自动复核脱敏结果是否残留原始地址。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `anonymize_logs` | Anonymize IPv4/IPv6 addresses in log text via `truncate`, `hmac_subnet`, or `redact`. |
| `bucket_by_cidr` | Aggregate addresses in logs into IPv4/IPv6 CIDR prefix buckets with counts. |
| `verify_zero_leak` | Verify processed log text contains zero raw addresses from original input. |
| `pseudonymize_ips` | Deterministically map a list of IPs using keyed HMAC-SHA-256 pseudonymization. |
| `extract_ip_inventory` | Inventory unique IPv4/IPv6 addresses, counts, and scope flags in log text. |

## CLI Usage / 命令行用法

```bash
python -m src.ip_log_anonymizer --list-tools
python -m src.ip_log_anonymizer --tool anonymize_logs --args '{"log_text": "<raw log>", "mode": "truncate"}'
```

## Python API Example / Python 调用示例

```python
from src.ip_log_anonymizer import handle_tool

out = handle_tool("extract_ip_inventory", {"log_text": sample_log_text})
print(out["ok"], out["result"]["unique_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
