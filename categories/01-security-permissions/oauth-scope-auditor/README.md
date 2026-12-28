# OAuth Scope & Flow Auditor / OAuth 权限范围与授权流审计器

Pure-Python 3.12 stdlib offline OAuth 2.0/OIDC scope and grant-flow least-privilege auditor.
纯 Python 3.12 标准库离线 OAuth 2.0/OIDC 权限范围与授权流最小权限审计插件。

- Homepage: <https://superai.fan/plugins/oauth-scope-auditor>
- License: MIT

## Features / 核心功能

- **Grant-Flow & PKCE Audit**: Flags deprecated `implicit` and `password` (ROPC) grants, missing or `plain` PKCE on public clients, insecure redirect URIs (HTTP/wildcard), and overly long access-token TTLs.
  **授权流与 PKCE 审计**：识别废弃隐式/密码授权流、公开客户端缺失或弱 `plain` PKCE、不安全回调地址与过长令牌有效期。
- **Scope Privilege Scoring**: Classifies scopes into read, write, destructive, offline, or admin tiers and detects wildcard (`*`, `repo:*`), admin, and unverified grants.
  **Scope 权限分级审计**：按只读/写入/删除/离线/管理员分级识别通配符与过度授权风险。
- **Conflict & SoD Detection**: Flags mutually risky combinations such as write+approve, read+export+offline, or billing+admin co-assignments.
  **权限冲突检测**：识别职责分离（SoD）与高危组合权限冲突。
- **Minimal Scope Recommendation & Revision Diff**: Computes unused granted scopes versus actually required operations and diffs before/after scope revisions.
  **最小权限推荐与变更对比**：对比实际需求与已授权 Scope，并跟踪版本间权限扩张或收紧。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_client_config` | Audit an OAuth 2.0/OIDC client configuration (grants, PKCE, redirects, TTL, scopes). |
| `audit_scope_grants` | Classify and risk-score a list of granted OAuth scopes. |
| `detect_scope_conflicts` | Detect mutually risky or segregation-of-duties scope combinations. |
| `recommend_minimal_scopes` | Compute minimal required scopes and identify excess over-privileged grants. |
| `compare_scope_revisions` | Diff before/after scope sets and flag privilege expansions or reductions. |

## CLI Usage / 命令行用法

```bash
python -m src.oauth_scope_auditor --list-tools
python -m src.oauth_scope_auditor --tool audit_scope_grants --args '{"scopes": ["openid", "profile", "admin:*"]}'
```

## Python API Example / Python 调用示例

```python
from src.oauth_scope_auditor import handle_tool

out = handle_tool("audit_client_config", {
    "config": {
        "client_id": "web-app",
        "client_type": "public",
        "grant_types": ["authorization_code"],
        "pkce_required": True,
        "pkce_method": "S256",
        "redirect_uris": ["https://app.example.com/callback"],
        "scopes": ["openid", "profile"],
    }
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
