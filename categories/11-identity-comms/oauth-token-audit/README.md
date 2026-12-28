# OAuth Discovery Linter / OAuth/OIDC 发现文档审计器

Offline OAuth 2.0 and OIDC discovery metadata linter built with pure Python 3.12 stdlib (zero network calls). Uses RFC 2606 mock URLs only.

纯 Python 3.12 标准库实现的离线 OAuth 2.0 与 OIDC 发现文档合规审计工具，零网络调用，仅使用 RFC 2606 示例地址。

## Features / 核心特性

- **RFC 8414 / OIDC Core linting / 标准元数据校验**: Validates `issuer`, authorization/token/JWKS/revocation/introspection endpoints, response types, and subject types.
- **Endpoint & HTTPS consistency / 端点一致性检查**: Detects plain HTTP endpoints, trailing-slash drift, query strings in `issuer`, and cross-domain endpoint anomalies.
- **Hardening scorecard / 安全加固评分**: Checks `S256` PKCE support, flags deprecated `implicit`/`password` grants, warns on `none`/`HS256` signing algorithms, and tracks `revocation_endpoint`.
- **Metadata diffing / 版本差异对比**: Compares two discovery documents to surface removed endpoints, added legacy grants, or changed algorithms.
- **Markdown audit report / 审计报告导出**: Outputs clean hardening scorecards and findings in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_discovery_metadata` | Validate required fields, grant/response types, PKCE, and signing algorithms. | 校验必填字段、授权/响应类型、PKCE 与签名算法。 |
| `check_endpoint_consistency` | Verify HTTPS, issuer format, and endpoint host alignment. | 检查 HTTPS、发行方格式与端点域名一致性。 |
| `score_oidc_hardening` | Compute a 0-100 hardening score and grade for a discovery document. | 计算发现文档的 0-100 安全加固评分与等级。 |
| `diff_discovery_docs` | Diff two discovery metadata revisions and flag breaking/risky shifts. | 对比两版发现文档并标记破坏性或高危变化。 |
| `render_discovery_markdown` | Export a Markdown scorecard summarizing discovery audit results. | 导出 Markdown 格式发现文档审计评分卡。 |

## CLI Usage / 命令行用法

```text
python src/oauth_token_audit.py --list-tools
python src/oauth_token_audit.py --tool score_oidc_hardening --args '{"doc":{"issuer":"https://auth.example.test","authorization_endpoint":"https://auth.example.test/authorize","jwks_uri":"https://auth.example.test/jwks","code_challenge_methods_supported":["S256"],"id_token_signing_alg_values_supported":["RS256"]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_discovery_metadata",
    {"doc": {"issuer": "https://auth.example.test", "code_challenge_methods_supported": ["S256"]}},
)
print(res["ok"], res["result"]["issue_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
