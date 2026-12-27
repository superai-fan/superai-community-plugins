# X.509 Certificate & Chain Auditor / X.509 证书与信任链审计器

Pure-Python 3.12 stdlib offline X.509/TLS certificate metadata, SAN matching, and chain auditor.
纯 Python 3.12 标准库离线 X.509/TLS 证书元数据、SAN 匹配与信任链审计插件。

- Homepage: <https://superai.fan/plugins/cert-x509-auditor>
- License: MIT

## Features / 核心功能

- **Certificate Hygiene Audit**: Checks validity windows, excessive lifetimes (>398 days), weak key sizes (RSA/ECDSA/Ed25519), deprecated SHA-1/MD5 signatures, and missing SANs.
  **证书合规审计**：校验有效期窗口、超长生命周期（>398天）、弱密钥强度、废弃签名算法与缺失 SAN。
- **RFC 6125 SAN Wildcard Matching**: Evaluates exact and single-label wildcard DNS patterns against requested hostnames, rejecting multi-label wildcard spoofing and bare TLD wildcards.
  **SAN 通配符主机名匹配**：遵循 RFC 6125 单标签通配符规则，拦截跨级匹配与宽泛通配风险。
- **Chain Linkage Verification**: Verifies subject-to-issuer linkage, AKI/SKI matching, CA basic constraints, self-signed leaf warnings, and root trust checks across ordered chains.
  **信任链完整性校验**：验证签发者衔接、AKI/SKI 对齐、CA 基本约束与自签名叶证书风险。
- **Expiry Urgency & Renewal Checklist**: Ranks certificate fleets by urgency score and generates prioritized renewal action checklists.
  **过期紧急度与续期清单**：按剩余天数与风险等级排序证书资产并输出可执行续期清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_certificate` | Audit a parsed X.509 certificate metadata dict for validity, key, and alg hygiene. |
| `verify_chain` | Verify issuer/subject linkage, CA constraints, and validity across a certificate chain. |
| `match_san_hostname` | Match a hostname against certificate SAN DNS entries per RFC 6125 rules. |
| `score_expiry_batch` | Score and prioritize a batch of certificates by expiry urgency. |
| `generate_renewal_checklist` | Generate a structured renewal and rotation checklist for a certificate. |

## CLI Usage / 命令行用法

```bash
python -m src.cert_x509_auditor --list-tools
python -m src.cert_x509_auditor --tool match_san_hostname --args '{"hostname": "api.example.com", "san_dns": ["*.example.com"]}'
```

## Python API Example / Python 调用示例

```python
from src.cert_x509_auditor import handle_tool

out = handle_tool("match_san_hostname", {
    "hostname": "api.example.com",
    "san_dns": ["*.example.com", "example.com"],
})
print(out["ok"], out["result"]["matched"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
