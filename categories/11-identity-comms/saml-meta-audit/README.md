# SAML 2.0 Metadata Auditor / SAML 2.0 元数据审计器

Pure-Python 3.12 stdlib offline SAML 2.0 IdP/SP XML metadata parser, security auditor, compatibility checker, and remediation checklist generator.
纯 Python 3.12 标准库离线 SAML 2.0 IdP/SP XML 元数据解析、安全审计、兼容性检查与修复清单生成工具。

- Homepage: <https://superai.fan/plugins/saml-meta-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe XML Metadata Parsing**: Blocks DTD/entity declarations before parsing `EntityDescriptor`, `IDPSSODescriptor`, and `SPSSODescriptor` blocks.
  **安全 XML 解析**：解析前拦截 DTD 与实体声明，提取实体 ID、绑定端点、NameIDFormat 与证书描述符。
- **Security Posture Audit**: Checks `validUntil` expiry, HTTPS enforcement, `WantAssertionsSigned`, `AuthnRequestsSigned`, `WantAuthnRequestsSigned`, and certificate expiry hints.
  **安全基线审计**：检查元数据过期时间、HTTPS 强约束、签名校验开关与证书有效性。
- **IdP-SP Compatibility Check**: Finds shared bindings and `NameIDFormat` values while catching mismatched request/assertion signing expectations.
  **IdP-SP 兼容性检查**：对比双方绑定协议、NameID 格式与签名配置一致性。
- **Actionable Checklist Export**: Produces prioritized Markdown remediation checklists from audit findings.
  **修复清单导出**：生成按优先级排序的 Markdown 加固清单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_saml_metadata` | Safely parse SAML 2.0 IdP/SP XML metadata into structured JSON. |
| `audit_saml_security` | Audit signing flags, HTTPS endpoints, expiry windows, and score security posture. |
| `check_idp_sp_compatibility` | Compare IdP and SP XML metadata for binding, NameID, and signing compatibility. |
| `extract_binding_endpoints` | List all SSO, SLO, and ACS endpoints with HTTPS checks. |
| `generate_saml_checklist` | Generate a prioritized Markdown remediation checklist. |

## CLI Usage / 命令行用法

```bash
python -m src.saml_meta_audit --list-tools
python -m src.saml_meta_audit --tool parse_saml_metadata --args '{"xml_content": "<EntityDescriptor entityID=\"https://sp.example.test\"><SPSSODescriptor WantAssertionsSigned=\"true\"/></EntityDescriptor>"}'
```

## Python API Example / Python 调用示例

```python
from src.saml_meta_audit import handle_tool

xml = '<EntityDescriptor entityID="https://sp.example.test"><SPSSODescriptor WantAssertionsSigned="true"/></EntityDescriptor>'
out = handle_tool("audit_saml_security", {"xml_content": xml})
print(out["ok"], out["result"]["score"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
