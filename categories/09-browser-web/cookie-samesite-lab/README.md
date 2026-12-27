# Cookie & SameSite Lab / Cookie 与 SameSite 安全实验室

Pure-Python 3.12 stdlib HTTP `Set-Cookie` parser, security auditor, and SameSite cookie-jar simulator.
纯 Python 3.12 标准库 HTTP `Set-Cookie` 解析、安全审计与 SameSite Cookie Jar 模拟插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 6265 Set-Cookie Parsing**: Parses single or multiple `Set-Cookie` headers with `Secure`, `HttpOnly`, `SameSite`, `Domain`, `Path`, `Max-Age`, `Expires`, `Partitioned`, and `Priority`.
  **RFC 6265 响应头解析**：解析单条或多条 `Set-Cookie` 响应头，提取全部属性并检查字节长度与语法异常。
- **Security Auditing**: Flags missing `Secure`/`HttpOnly`, `SameSite=None` without `Secure`, `__Host-`/`__Secure-` prefix violations, excessive `Max-Age` (>400 days), overly broad domains, and duplicates.
  **安全属性审计**：检测缺失安全标记、`SameSite=None` 未加 `Secure`、前缀违规、超长有效期、过宽域名及重复 Cookie。
- **Cookie-Jar & SameSite Simulation**: Replays responses and cross-site/same-site requests offline to verify which cookies are sent under `Strict`, `Lax`, and `None` rules.
  **Cookie Jar 与跨站模拟**：离线回放响应与请求序列，精确模拟 `Strict`、`Lax`、`None` 与顶层导航发送策略。
- **Header Hardening**: Upgrades weak `Set-Cookie` headers into hardened variants and returns before/after diffs.
  **响应头加固**：自动生成符合最佳实践的加固 `Set-Cookie` 响应头并输出变更对比。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_set_cookie` | Parse one or more `Set-Cookie` header strings into structured attributes. |
| `audit_cookies` | Audit `Set-Cookie` headers for security gaps, prefix rules, and lifetime caps. |
| `explain_samesite` | Explain whether a cookie is sent for a specific request context and initiator. |
| `simulate_cookie_jar` | Simulate browser cookie storage and matching across responses and requests. |
| `harden_set_cookie` | Generate hardened `Set-Cookie` headers with before/after audit diff. |

## CLI Usage / 命令行用法

```bash
python -m src.cookie_samesite_lab --list-tools
python -m src.cookie_samesite_lab --tool audit_cookies --args '{"headers": ["sid=demo; Path=/"]}'
```

## Python API Example / Python 调用示例

```python
from src.cookie_samesite_lab import handle_tool

out = handle_tool("audit_cookies", {"headers": ["__Host-sid=demo; Secure; HttpOnly; SameSite=Lax; Path=/"]})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
