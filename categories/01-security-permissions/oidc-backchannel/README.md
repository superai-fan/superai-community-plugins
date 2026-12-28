# OIDC Back-Channel & Front-Channel Logout Auditor / OIDC 后台与前台登出协议审计器

Offline validator and simulator for OpenID Connect Back-Channel Logout (`logout_token`) and Front-Channel Logout URI specifications. Verifies `iss`, `aud`, `iat`, `jti`, `events` URI, `sid`/`sub` presence, explicit `nonce` prohibition, and multi-RP logout fanout outcomes. Pure Python 3.12 stdlib, zero network calls.

用于 OpenID Connect 后台登出（`logout_token`）与前台登出规范的离线校验与模拟器：核验 `iss`/`aud`/`iat`/`jti`/`events` URI、`sid`/`sub` 规则、禁用 `nonce` 约束，并模拟多依赖方（RP）扇出注销结果。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Logout Token Validation**: Enforce RFC/OIDC Back-Channel Logout 1.0 claim rules (`events` URI object, `nonce` forbidden, at least one of `sub`/`sid`, positive `iat`/`jti`, matching `iss`/`aud`).
- **Front-Channel URI Audit**: Validate `frontchannel_logout_uri` syntax, HTTPS requirement, and required `iss`/`sid` query-parameter handling flags.
- **Discovery Metadata Check**: Audit IdP discovery document keys for logout capability consistency.
- **Multi-RP Fanout Simulation**: Model logout propagation across registered Relying Parties (success, timeout, retry, partial failure) to spot lingering-session risks.
- **Replay & Window Check**: Reject reused `jti` identifiers and expired/future-skewed `iat` timestamps.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_logout_token` | Validate OIDC Back-Channel logout_token claims / 校验 OIDC 后台 logout_token 声明 |
| `validate_frontchannel_uri` | Audit front-channel logout URI and session flags / 审计前台登出 URI 与参数策略 |
| `check_discovery_logout` | Check IdP discovery metadata for logout support / 核验 IdP 发现文档登出能力配置 |
| `simulate_rp_fanout` | Simulate multi-RP logout fanout and lingering risk / 模拟多 RP 注销扇出与残留会话风险 |
| `build_logout_token_stub` | Generate a spec-compliant mock logout_token payload / 生成符合规范的测试 logout_token 载荷 |

## CLI Usage / 命令行用法

```bash
python -m src.oidc_backchannel --list-tools
python -m src.oidc_backchannel --tool build_logout_token_stub --args '{"issuer":"https://idp.example.org","client_id":"app-1","sid":"sess-42"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

stub = handle_tool(
    "build_logout_token_stub",
    {"issuer": "https://idp.example.org", "client_id": "app-1", "sid": "sess-42"},
)["result"]["claims"]
res = handle_tool(
    "validate_logout_token",
    {"claims": stub, "expected_issuer": "https://idp.example.org", "expected_audience": "app-1"},
)
print(res["ok"], res["result"]["valid"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
