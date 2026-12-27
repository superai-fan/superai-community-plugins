# Email Auth DNS Auditor / 邮件认证 DNS 审计器

Pure-Python 3.12 stdlib offline parser, validator, and hardening generator for SPF, DKIM, and DMARC DNS TXT records.
纯 Python 3.12 标准库离线邮件认证 DNS 记录解析、校验与加固生成工具，覆盖 SPF、DKIM 与 DMARC。

- Homepage: <https://superai.fan/plugins/email-auth-auditor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **SPF Audit & Lookup Budget**: Parses SPF v1 mechanisms, qualifiers, and modifiers; validates IPv4/IPv6 CIDR syntax; counts RFC 7208 DNS lookups against the 10-lookup limit with recursive nested resolution and cycle detection.
  **SPF 审计与查询预算**：解析 SPF v1 机制、限定符与修饰符，校验 CIDR 格式，按 RFC 7208 统计 DNS 查询次数（上限 10 次），支持嵌套记录递归展开与环检测。
- **DKIM Tag-Value Validation**: Parses DKIM1 tag-value records, checks duplicate/missing tags, validates base64 public keys, estimates RSA/Ed25519 key strength, and detects revocation or testing mode flags.
  **DKIM 标签与公钥校验**：解析 DKIM1 标签键值对，检查缺失/重复标签、测试模式与吊销状态，验证 Base64 公钥并估算 RSA/Ed25519 密钥强度。
- **DMARC Policy Audit**: Audits `p`/`sp`/`pct`/`adkim`/`aspf`/`rua`/`ruf`/`fo`/`ri` tags, validates `mailto:` reporting URIs, and scores enforcement strength.
  **DMARC 策略审计**：全面审计策略强度、子域策略、抽样比例、标识符对齐模式及报表邮箱语法。
- **Domain Posture Scoring & Hardening**: Produces weighted spoofing-protection score, letter grade, prioritized remediation actions, and hardened TXT record templates.
  **域防伪造评分与加固生成**：给出综合评分、风险等级、修复优先级及可直接发布的加固 TXT 记录模板。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_spf` | Parse and audit an SPF TXT record with RFC 7208 DNS lookup counting. |
| `audit_dkim` | Validate DKIM1 tag-value syntax, base64 key format, and strength hints. |
| `audit_dmarc` | Audit DMARC1 policy, alignment, percentage, and reporting URIs. |
| `score_domain_posture` | Compute combined spoofing-protection score across SPF, DKIM, and DMARC. |
| `generate_hardened_records` | Generate hardened SPF, DMARC, and DKIM TXT record templates. |

## CLI Usage / 命令行用法

```bash
python -m src.email_auth_auditor --list-tools
python -m src.email_auth_auditor --tool audit_dmarc --args '{"record": "v=DMARC1; p=reject; rua=mailto:dmarc@example.com", "domain": "example.com"}'
```

## Python API Example / Python 调用示例

```python
from src.email_auth_auditor import handle_tool

out = handle_tool("audit_spf", {"record": "v=spf1 include:_spf.example.com -all"})
print(out["ok"], out["result"]["lookup_count"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
