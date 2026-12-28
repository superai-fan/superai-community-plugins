# Mobile App Security Review Skill / 移动端应用安全评审技能包

Offline OWASP MASVS-inspired mobile app security review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线移动端安全评审技能包，零网络调用，覆盖硬件安全存储、TLS 证书绑定、深度链接安全、WebView 隔离与发布加固检查。

## Features / 核心特性
- **Storage & TLS auditor**: Verify OS hardware-backed keystore/keychain, no plaintext creds, cleartext blocked, TLS 1.2+, and backup pinning.
- **Deep-link & WebView check**: Audit verified App/Universal Links, strict URI allowlists, disabled WebView file access, and origin-checked JS bridges.
- **Release hardening auditor**: Catch debug flags, missing obfuscation/stripping, embedded credentials, and OS cloud-backup leaks.
- **MASVS checklist builder**: Emit `L1` or `L2` mobile security review checklists.
- **Markdown sign-off report**: Combine all sections into a clear release security review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_mobile_storage_tls` | Audit OS keystore/keychain usage, cleartext blocking, TLS floor, and pinning. |
| `audit_deeplinks_webview` | Audit verified deep links, URI allowlists, WebView file access, and JS bridges. |
| `audit_release_hardening` | Check debug flags, obfuscation, embedded tokens, and backup exclusion. |
| `build_masvs_checklist` | Generate an OWASP MASVS-inspired checklist for `L1` or `L2`. |
| `render_mobile_sec_review` | Render a Markdown mobile app security review report. |

## CLI Usage / 命令行用法
```text
python -m src.mobile_sec_skill --list-tools
python -m src.mobile_sec_skill --tool build_masvs_checklist --args '{"level":"L2"}'
```

## Python API / Python 调用示例
```python
from src.mobile_sec_skill import handle_tool

res = handle_tool(
    "audit_deeplinks_webview",
    {"verified_app_links": True, "uri_allowlist_enforced": True, "webview_file_access_disabled": True, "webview_js_bridge_restricted": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
