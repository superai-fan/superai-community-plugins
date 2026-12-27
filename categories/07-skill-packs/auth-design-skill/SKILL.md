---
name: auth-design-skill
description: Bilingual authentication and session architecture review skill for auditing OIDC/PKCE, passkeys/WebAuthn, MFA recovery, CSRF defenses, rotation, and revocation checklists.
---

# Authentication & Session Design Skill / 认证与会话安全架构评审技能包

## When to Use / 适用场景
- Designing or reviewing user login, SSO, passkey onboarding, MFA enrollment, or session management flows.
- Conducting pre-launch security reviews for web, SPA, mobile, or B2B enterprise identity layers.
- 在设计或评审 OIDC 登录、Passkeys/WebAuthn、MFA 恢复、CSRF 防护及会话轮换吊销机制时使用。

## Workflow / 标准评审流程
1. **Audit OIDC & PKCE / 审计 OIDC 与 PKCE**: Call `audit_oidc_pkce` to enforce Authorization Code + PKCE (`S256`), `state`/`nonce` validation, exact redirect URI matching, and removal of implicit/password flows.
2. **Audit MFA & Passkeys / 审计 MFA 与通行密钥**: Call `audit_mfa_passkeys` to verify phishing-resistant options (WebAuthn), hashed single-use recovery codes, step-up checks, and rate-limited verification.
3. **Audit Session & CSRF / 审计会话与 CSRF**: Call `audit_session_csrf` to confirm `HttpOnly`, `Secure`, `SameSite` flags, CSRF defenses, bounded idle/absolute TTLs, session rotation on privilege elevation, and instant revocation.
4. **Build Tailored Checklist / 生成定制清单**: Call `build_auth_checklist` for web, mobile, or B2B enterprise apps.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_auth_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Modern OAuth/OIDC**: Authorization Code + PKCE (`S256`), exact redirect URI match, `state` & `nonce` checked.
- [ ] **Phishing-resistant MFA**: Passkeys/WebAuthn available; recovery codes stored hashed & single-use only.
- [ ] **Hardened cookies & CSRF**: `HttpOnly`, `Secure`, `SameSite=Lax/Strict`, plus explicit CSRF tokens on state-changing routes.
- [ ] **Rotation & revocation**: Session IDs rotated on login/elevation; logout and compromise revoke server-side sessions immediately.

## Example / 调用示例
```json
{
  "tool": "audit_oidc_pkce",
  "args": {
    "grant_type": "authorization_code",
    "pkce_method": "S256",
    "validates_state": true,
    "validates_nonce": true,
    "exact_redirect_uri": true
  }
}
```
