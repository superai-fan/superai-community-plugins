# HTTP Permissions-Policy Auditor (`superai-http-permissions`)

Offline HTTP `Permissions-Policy` header parser, risk auditor, preset generator, and embedded-frame `allow=` consistency checker.
离线解析并审计 HTTP `Permissions-Policy` 权限响应头，检测高风险浏览器能力暴露并生成安全预设。

## Features / 核心功能

- Parse RFC 8941 Dictionary Structured-Field `Permissions-Policy` directives (e.g., `camera=(), geolocation=(self "https://maps.example.com")`).
- Flag wildcard `*` allowlists, insecure `http://` origin allowances, and missing locks on sensitive features (`camera`, `microphone`, `geolocation`, `usb`, `payment`, `midi`, `clipboard-read`).
- Generate hardened presets (`strict`, `balanced`, `media_app`).
- Check HTML embedded-frame `allow=` attribute tokens against the parent document's `Permissions-Policy` to catch blocked delegations or over-broad grants.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_permissions_policy` | Parse an HTTP `Permissions-Policy` header into structured allowlists and syntax warnings. |
| `audit_permissions_policy` | Audit directives for wildcard grants, sensitive exposed APIs, and insecure origins. |
| `generate_permissions_preset` | Generate a hardened `Permissions-Policy` header string for `strict`, `balanced`, or `media_app`. |
| `check_embed_allow_parity` | Compare an embedded-frame `allow=` attribute against a parent `Permissions-Policy` header. |
| `permissions_policy_summary` | Combine parsing, risk audit, and preset recommendations into one report. |

## CLI Usage / 命令行用法

```bash
python -m src.http_permissions --list-tools
python -m src.http_permissions --tool audit_permissions_policy --args '{"header": "camera=(), microphone=(), geolocation=(self)"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("audit_permissions_policy", {"header": "camera=*, geolocation=(self)"})
assert res["ok"] is True
print(res["result"]["score"], res["result"]["findings"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
