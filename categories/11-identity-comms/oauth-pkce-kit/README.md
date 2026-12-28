# OAuth 2.0 PKCE & State Kit / OAuth 2.0 PKCE 与 State 工具包

Pure-Python 3.12 stdlib offline RFC 7636 PKCE (`S256`) generator/verifier, `state` nonce entropy auditor, and OAuth 2.0 authorization URL validator.
纯 Python 3.12 标准库离线 RFC 7636 PKCE（`S256`）生成校验器、`state` 随机串熵值审计与 OAuth 2.0 授权 URL 安全校验工具。

- Homepage: <https://superai.fan/plugins/oauth-pkce-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 7636 `S256` Pair Generation**: Creates unreserved-charset `code_verifier` (43-128 chars) and unpadded Base64URL SHA-256 `code_challenge` with optional deterministic test seeds.
  **RFC 7636 挑战对生成**：生成合规 `code_verifier` 与 `S256` `code_challenge`，支持测试用确定性种子。
- **Constant-Time Verification**: Verifies `code_verifier` against `code_challenge` via `hmac.compare_digest` while guarding against `plain` downgrade attacks.
  **恒定时间验证**：防止时序侧信道并拦截弱 `plain` 方法降级。
- **`state` Nonce Entropy Auditor**: Estimates Shannon entropy bits, checks length and repetitive patterns, and flags weak CSRF protection values.
  **`state` 熵值审计**：估算信息熵比特数、检查长度与重复模式风险。
- **Authorization URL Builder & Validator**: Enforces HTTPS, `response_type=code`, exact `redirect_uri`, `state`, and `code_challenge_method=S256`.
  **授权 URL 构建与审计**：校验 HTTPS、授权码模式、重定向地址与 PKCE 参数完整性。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_pkce_pair` | Generate an RFC 7636 `code_verifier` and `S256` `code_challenge` pair. |
| `verify_pkce_pair` | Verify `code_verifier` against `code_challenge` in constant time. |
| `audit_state_nonce` | Audit OAuth `state` nonce length, charset diversity, and entropy bits. |
| `validate_auth_url` | Audit an OAuth 2.0 authorization URL for PKCE, HTTPS, and flow safety. |
| `build_auth_url` | Build and validate a compliant RFC 7636 authorization URL. |

## CLI Usage / 命令行用法

```bash
python -m src.oauth_pkce_kit --list-tools
python -m src.oauth_pkce_kit --tool generate_pkce_pair --args '{"length": 64}'
```

## Python API Example / Python 调用示例

```python
from src.oauth_pkce_kit import handle_tool

pair = handle_tool("generate_pkce_pair", {"length": 64})["result"]
chk = handle_tool("verify_pkce_pair", {"code_verifier": pair["code_verifier"], "code_challenge": pair["code_challenge"]})
print(chk["ok"], chk["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
