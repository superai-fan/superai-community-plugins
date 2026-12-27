# DNS Zonefile & DNSSEC Auditor / DNS 区域文件与 DNSSEC 审计器

Pure-Python 3.12 stdlib offline RFC 4034/4035 DNS zonefile and DNSSEC record linter.
纯 Python 3.12 标准库离线 RFC 4034/4035 DNS 区域文件与 DNSSEC 记录审计插件。

- Homepage: <https://superai.fan/plugins/dnssec-zone-audit>
- License: MIT

## Features / 核心功能

- **Zonefile Parsing**: Parses BIND-style `$TTL`, `$ORIGIN`, `SOA`, `NS`, `A`, `AAAA`, `CNAME`, `MX`, `TXT`, `CAA`, `DNSKEY`, `DS`, and `RRSIG` records offline.
  **区域文件解析**：纯离线解析常见 DNS 与 DNSSEC 资源记录。
- **Zone Hygiene Checks**: Validates SOA serial format and timer ratios, TTL bounds, NS redundancy (>=2), MX priorities, missing CAA records, CNAME-at-apex conflicts, and dangling CNAME cues.
  **区域规范检查**：校验 SOA 计时器、TTL 上下限、NS 冗余、MX 优先级、CAA 签发限制与 apex CNAME 冲突。
- **DNSSEC Algorithm & Digest Audit**: Flags deprecated algorithms (`RSAMD5`, `DSA`, `RSASHA1`, `SHA-1` DS digest) and recommends modern `ECDSAP256SHA256` (13) or `ED25519` (15) with `SHA-256` DS digest (2).
  **DNSSEC 算法与摘要审计**：识别废弃签名与哈希算法，推荐 ECDSA P-256 与 Ed25519。
- **RRSIG Expiration Monitoring**: Detects expired, soon-expiring, or not-yet-valid `RRSIG` signatures with urgency scoring.
  **RRSIG 过期监测**：检测已过期、临期与尚未生效的签名记录。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_zonefile` | Parse a BIND-style zonefile string into normalized record dicts. |
| `audit_zone_records` | Audit parsed zone records for SOA, TTL, NS, MX, CAA, and CNAME issues. |
| `audit_dnssec_records` | Audit DNSKEY and DS algorithms/digests and zone-signing flags. |
| `check_rrsig_expiry` | Validate RRSIG inception/expiration windows against a reference timestamp. |
| `score_zone_health` | Run full zone + DNSSEC + RRSIG audit and return 0-100 health score. |

## CLI Usage / 命令行用法

```bash
python -m src.dnssec_zone_audit --list-tools
python -m src.dnssec_zone_audit --tool parse_zonefile --args '{"zone_text": "$TTL 3600\n@ IN NS ns1.example.com.\n"}'
```

## Python API Example / Python 调用示例

```python
from src.dnssec_zone_audit import handle_tool

out = handle_tool("audit_dnssec_records", {
    "dnskeys": [{"flags": 257, "protocol": 3, "algorithm": 13}],
    "ds_records": [{"key_tag": 12345, "algorithm": 13, "digest_type": 2}],
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
