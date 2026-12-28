# HTTP Digest (RFC 9530) Verifier (`superai-http-digest-check`)

Offline RFC 9530 HTTP `Content-Digest`, `Repr-Digest`, and `Want-Content-Digest` structured-field parser, generator, and SHA-256/SHA-512 integrity verifier.
离线解析、生成、校验并协商 RFC 9530 HTTP 摘要完整性响应头。

## Features / 核心功能

- Parse RFC 9530 Dictionary Structured Fields (`sha-256=:...:`, `sha-512=:...:`) and flag deprecated or malformed syntax.
- Generate canonical `Content-Digest` and `Repr-Digest` headers for UTF-8 payloads or base64-encoded bytes.
- Verify body integrity against one or more digest entries using constant-time `hmac.compare_digest`.
- Parse `Want-Content-Digest` / `Want-Repr-Digest` preference weights (`0..10`) and negotiate the strongest mutually supported algorithm.
- Audit deprecated legacy `Digest:` usage and weak algorithms (`md5`, `sha`, `sha-1`).

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_digest_header` | Parse RFC 9530 `Content-Digest` or `Repr-Digest` dictionary entries into algorithm/byte metadata. |
| `generate_digest_header` | Compute RFC 9530 digest header value (`sha-256`, `sha-512`) for a text or base64 payload. |
| `verify_content_digest` | Verify payload bytes against a `Content-Digest` / `Repr-Digest` header using constant-time comparison. |
| `negotiate_want_digest` | Parse `Want-Content-Digest` preference weights and choose the best supported digest algorithm. |
| `audit_digest_header` | Audit digest headers for weak/deprecated algorithms, malformed byte sequences, and syntax issues. |

## CLI Usage / 命令行用法

```bash
python -m src.http_digest_check --list-tools
python -m src.http_digest_check --tool generate_digest_header --args '{"body": "hello world", "algorithms": ["sha-256"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

gen = handle_tool("generate_digest_header", {"body": '{"ok":true}', "algorithms": ["sha-256"]})
header = gen["result"]["header_value"]
check = handle_tool("verify_content_digest", {"body": '{"ok":true}', "header": header})
assert check["ok"] is True and check["result"]["verified"] is True
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
