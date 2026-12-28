---
name: mobile-sec-skill
description: Bilingual OWASP MASVS-inspired mobile app security review skill for auditing secure storage, TLS pinning, deep links, WebView isolation, and release hardening.
---

# Mobile App Security Review Skill / 移动端应用安全评审技能包

## When to Use / 适用场景
- Before submitting iOS/Android releases or conducting periodic mobile security assessments.
- Hardening credential storage, network pinning, deep-link routing, embedded WebViews, and release builds.
- 在移动端版本发版前评审硬件安全存储、TLS 证书固定、深度链接、WebView 隔离与包加固措施。

## Workflow / 标准评审流程
1. **Audit Storage & TLS / 审计安全存储与 TLS**: Call `audit_mobile_storage_tls` to verify OS keystore/keychain use, zero plaintext creds, disabled cleartext HTTP, TLS 1.2+, and backup-pin rotation.
2. **Audit Deep Links & WebView / 审计深度链接与 WebView**: Call `audit_deeplinks_webview` for verified App Links / Universal Links, URI allowlists, disabled WebView file access, and restricted JS bridges.
3. **Audit Release Hardening / 审计发布包加固**: Call `audit_release_hardening` to confirm debug flags disabled, obfuscation/symbol stripping enabled, zero hardcoded tokens, and sensitive OS backup exclusion.
4. **Build MASVS Checklist / 生成 MASVS 检查表**: Call `build_masvs_checklist` for `L1` (standard) or `L2` (defense-in-depth).
5. **Render Sign-Off Report / 输出评审报告**: Call `render_mobile_sec_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Hardware-backed storage**: Sensitive tokens stored exclusively in OS Keystore/Keychain; excluded from cloud backups.
- [ ] **Strict TLS**: Cleartext disabled; TLS 1.2+ enforced; pinning includes backup pin and rotation plan.
- [ ] **Safe WebViews & deep links**: Verified domain links, file access off, strict origin allowlist before JS bridges.
- [ ] **Hardened release builds**: Debuggable off, symbols stripped, zero embedded API keys.

## Example / 调用示例
```json
{
  "tool": "audit_mobile_storage_tls",
  "args": {
    "hardware_backed_keystore": true,
    "no_plaintext_creds": true,
    "cleartext_disabled": true,
    "tls_min_1_2": true,
    "tls_pinning_enabled": true,
    "backup_pin_configured": true
  }
}
```
