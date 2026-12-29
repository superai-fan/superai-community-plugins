# SPIFFE/SPIRE SVID & Selector Auditor / SPIFFE/SPIRE SVID 与选择器审计器

Offline auditor for SPIFFE/SPIRE trust-domain bundles, workload registration entries, attestation selectors (`k8s:*`, `unix:*`, `docker:*`), and X.509/JWT-SVID TTL rotation windows. Operates solely on parsed metadata dicts with zero private keys and zero network calls.

离线 SPIFFE/SPIRE 信任域、工作负载注册条目、证明选择器及 X.509/JWT-SVID 轮换窗口审计器，仅处理解析后的元数据，不接触私钥，零网络调用。

## Features / 核心功能

- **Trust-Domain & Path Linting**: Validate SPIFFE ID length (<=2048), lowercase domain rules, and reject wildcards/ports/empty segments.
- **Registration Entry Selector Audit**: Flag overly weak selectors (`unix:uid:0`, single broad `k8s:ns:*` without `sa`, missing `parent_id`), and selector collisions.
- **SVID Rotation Check**: Verify `ttl_sec` against best-practice short-lived caps (X.509-SVID <= 24h, JWT-SVID <= 1h) and SPIRE's 50% renewal window.
- **Federation Bundle Audit**: Validate cross-domain trust federation refresh hints and expiration intervals.
- **Selector Specificity Score**: Quantify attestation strength for each registration entry to highlight impersonation risk.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_registration_entries` | Audit SPIRE registration entries and selectors / 审计 SPIRE 注册条目与选择器 |
| `check_svid_ttl` | Validate X.509/JWT-SVID TTL and renewal timing / 核验 SVID 存活时间与续期点 |
| `score_selector_strength` | Score attestation selector specificity (0-100) / 评估选择器特异性强度 |
| `audit_federation_config` | Check trust-domain federation refresh and expiry / 审计跨域联邦配置风险 |
| `detect_entry_collisions` | Spot duplicate/shadowed SPIFFE workload entries / 检测重复或冲突注册条目 |

## CLI Usage / 命令行用法

```bash
python -m src.spiffe_svid_audit --list-tools
python -m src.spiffe_svid_audit --tool check_svid_ttl --args '{"svid_type":"x509","ttl_sec":3600}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_selector_strength",
    {"selectors": ["k8s:ns:payments", "k8s:sa:ledger", "k8s:container-image:registry.example.org/ledger@sha256:abc"]},
)
print(res["ok"], res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
