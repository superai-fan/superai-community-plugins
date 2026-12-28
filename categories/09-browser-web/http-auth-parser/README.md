# HTTP Auth Header Parser & Auditor / HTTP 认证响应头解析审计器

Pure-Python 3.12 stdlib RFC 9110/7235 HTTP `Authorization` and `WWW-Authenticate` parser, auditor, and builder.
纯 Python 3.12 标准库 RFC 9110/7235 HTTP `Authorization` 与 `WWW-Authenticate` 解析、审计与构建插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Challenge & Credential Parsing**: Parses single or multi-challenge `WWW-Authenticate` headers and `Authorization` headers across `Basic`, `Bearer`, `Digest`, and `HOBA`, handling quoted strings and escaped quotes.
  **挑战与凭据头解析**：解析多挑战 `WWW-Authenticate` 与 `Authorization` 响应头，支持引号转义与 `Basic`/`Bearer`/`Digest`/`HOBA`。
- **Security Auditing**: Flags `Basic` over plain HTTP, weak `Digest` algorithms (`MD5`), missing `realm`, malformed Bearer syntax, missing `error` metadata, and unquoted param issues.
  **安全审计**：检测明文 HTTP 下的 `Basic` 认证、弱 `Digest` 算法（`MD5`）、缺失 `realm`、畸形 `Bearer` 与参数规范问题。
- **Redacted Inspection**: Safely masks credential payloads in parsed `Authorization` output to prevent accidental log exposure.
  **脱敏展示**：默认对凭据载荷执行安全掩码脱敏，降低日志泄露风险。
- **Challenge Builder**: Formats clean RFC 9110 `WWW-Authenticate` headers with validated params and proper quote escaping.
  **挑战头构建器**：生成合规且正确转义的 `WWW-Authenticate` 响应头。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_authorization` | Parse an HTTP `Authorization` header with safe credential redaction. |
| `parse_www_authenticate` | Parse single or multi-challenge HTTP `WWW-Authenticate` headers. |
| `audit_auth_headers` | Audit `Authorization` / `WWW-Authenticate` headers for RFC compliance and weaknesses. |
| `build_www_authenticate` | Build a formatted `WWW-Authenticate` challenge header from scheme and params. |
| `compare_auth_schemes` | Compare transport/security properties of `Basic`, `Bearer`, `Digest`, and `HOBA`. |

## CLI Usage / 命令行用法

```bash
python -m src.http_auth_parser --list-tools
python -m src.http_auth_parser --tool compare_auth_schemes --args '{"scheme_a": "Basic", "scheme_b": "Bearer"}'
```

## Python API Example / Python 调用示例

```python
from src.http_auth_parser import handle_tool

out = handle_tool("parse_www_authenticate", {"header": 'Bearer realm="api", error="invalid_scope"'})
print(out["ok"], out["result"]["challenges"][0]["scheme"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
