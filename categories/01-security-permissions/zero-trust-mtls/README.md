# Zero-Trust mTLS Identity & Rotation Auditor / 零信任 mTLS 身份与轮换审计器

Offline mTLS peer-identity SAN and SPIFFE-ID policy validator and certificate-rotation overlap auditor. Operates solely on parsed certificate metadata dicts with zero raw private keys and zero network access.

离线 mTLS 对端身份 SAN/SPIFFE-ID 策略校验与证书轮换重叠期审计工具，仅处理解析后的证书元数据字典，不接触私钥，零网络调用。

## Features / 核心功能

- **SPIFFE ID Parsing & Validation**: Parse `spiffe://<trust-domain>/<path>` URIs, reject wildcards, query strings, fragments, and uppercase trust domains.
- **Peer Authorization Check**: Evaluate client SANs (SPIFFE IDs and DNS names) against allow/deny identity policies with exact and prefix matching.
- **Certificate Metadata Audit**: Inspect parsed TLS metadata (validity window, key algorithm/size, EKU flags, trust domain consistency).
- **Rotation Overlap Audit**: Verify active vs. next certificate overlap intervals to prevent cutover outages and flag excessive overlap drift.
- **Mesh Identity Matrix**: Validate a list of service-to-service mTLS rules against a fleet inventory of peer certs to uncover gaps and overly broad grants.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `parse_spiffe_id` | Parse and validate a SPIFFE ID URI / 解析并校验 SPIFFE ID 标识 |
| `evaluate_peer_policy` | Check peer SAN metadata against mTLS authz rules / 按授权策略核验对端 SAN 身份 |
| `audit_cert_metadata` | Audit parsed leaf cert metadata for weak settings / 审计解析后的证书元数据强度 |
| `audit_rotation_overlap` | Verify active/next cert rotation overlap window / 审计新旧证书轮换重叠窗口 |
| `audit_mesh_matrix` | Check service-to-service allow rules for drift / 校验服务网格 mTLS 授权矩阵 |

## CLI Usage / 命令行用法

```bash
python -m src.zero_trust_mtls --list-tools
python -m src.zero_trust_mtls --tool parse_spiffe_id --args '{"spiffe_id":"spiffe://example.org/ns/prod/sa/api"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_rotation_overlap",
    {
        "active": {"serial": "01", "not_before": "2026-01-01T00:00:00Z", "not_after": "2026-01-10T00:00:00Z"},
        "next": {"serial": "02", "not_before": "2026-01-08T00:00:00Z", "not_after": "2026-01-17T00:00:00Z"},
        "min_overlap_hours": 24,
    },
)
print(res["ok"], res["result"]["status"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
