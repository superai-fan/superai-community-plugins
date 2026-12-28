# OIDC Dynamic Client Linter / OIDC 动态客户端注册校验器

Offline RFC 7591 OIDC Dynamic Client Registration (DCR) metadata validator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 7591 OIDC 动态客户端注册元数据校验工具，零网络调用。

## Features / 核心特性

- **Redirect URI security audit / 回调地址审计**: Rejects wildcards, URL fragments, plain HTTP (outside optional localhost mode), and mismatched native/web schemes.
- **Grant & response parity / 授权与响应一致性**: Verifies `authorization_code` aligns with `code`, flags legacy `implicit`/`password` grants, and checks `jwks_uri` vs `private_key_jwt`.
- **Auth method hygiene / 认证方式校验**: Audits `none` (public clients), `client_secret_basic/post`, and `private_key_jwt` consistency with client type.
- **Hardening scorecard / 安全评分卡**: Scores client registration metadata out of 100 with clear grades and remediation steps.
- **Markdown audit report / 报告导出**: Produces clean DCR review tables in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_dcr_metadata` | Validate full RFC 7591 client registration metadata objects. | 完整校验 RFC 7591 动态客户端注册元数据。 |
| `check_redirect_uris` | Audit `redirect_uris` for fragments, wildcards, HTTPS, and duplicates. | 检查回调地址中的通配符、片段、HTTPS 与重复项。 |
| `check_grant_response_parity` | Verify consistency between `grant_types` and `response_types`. | 校验 `grant_types` 与 `response_types` 的配对一致性。 |
| `score_client_registration` | Compute a 0-100 hardening score and grade for client metadata. | 计算客户端注册元数据的 0-100 加固评分与等级。 |
| `render_dcr_markdown` | Export a concise Markdown DCR validation scorecard. | 输出简洁的 Markdown 客户端注册校验评分卡。 |

## CLI Usage / 命令行用法

```text
python src/oidc_frontchan.py --list-tools
python src/oidc_frontchan.py --tool check_redirect_uris --args '{"redirect_uris":["https://example.com/callback"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("check_redirect_uris", {"redirect_uris": ["https://example.com/callback"]})
print(res["ok"], res["result"]["valid"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
