# Authentication & Session Design Skill / 认证与会话安全架构评审技能包

Offline authentication and session architecture review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线认证与会话安全架构评审技能包，零网络调用，覆盖 OIDC/PKCE 流程、Passkeys/WebAuthn、MFA 恢复码、CSRF 防护、会话轮换与即时吊销审查。

## Features / 核心特性
- **OIDC & PKCE auditor**: Flag legacy implicit/password grants, missing/plain PKCE, missing `state`/`nonce`, and wildcard redirect URIs.
- **MFA & passkey review**: Validate WebAuthn/passkeys support, hashed single-use recovery codes, rate limits, and step-up authentication.
- **Session & CSRF checker**: Audit cookie attributes, CSRF defenses, idle/absolute timeouts, rotation on login/escalation, and revocation support.
- **Tailored checklist**: Emit checklists for `web_spa`, `mobile`, or `b2b_enterprise` profiles.
- **Markdown sign-off report**: Combine all sections into a clear security review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_oidc_pkce` | Audit OIDC/OAuth grant type, PKCE S256, state/nonce, and redirect URI safety. |
| `audit_mfa_passkeys` | Audit WebAuthn/passkeys, MFA recovery code hygiene, and verification throttling. |
| `audit_session_csrf` | Check cookie security flags, CSRF defense, TTL bounds, rotation, and revocation. |
| `build_auth_checklist` | Generate a tailored auth & session review checklist by client profile. |
| `render_auth_review` | Render a Markdown authentication & session architecture review report. |

## CLI Usage / 命令行用法
```text
python -m src.auth_design_skill --list-tools
python -m src.auth_design_skill --tool audit_oidc_pkce --args '{"grant_type":"authorization_code","pkce_method":"S256","validates_state":true,"validates_nonce":true,"exact_redirect_uri":true}'
```

## Python API / Python 调用示例
```python
from src.auth_design_skill import handle_tool

res = handle_tool(
    "audit_session_csrf",
    {"http_only": True, "secure_cookie": True, "same_site": "Lax", "csrf_protection": True, "rotates_on_login": True, "revocation_supported": True, "idle_timeout_min": 30, "absolute_timeout_hours": 12},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
