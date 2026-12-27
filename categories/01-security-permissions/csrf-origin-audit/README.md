# CSRF Defense & Origin Policy Auditor / CSRF 防护与 Origin 策略审计器

Offline Cross-Site Request Forgery (CSRF) defense policy auditor and request simulator built with pure Python 3.12 standard library. Audits `Origin`, `Referer`, `Sec-Fetch-Site`, `SameSite` cookie flags, double-submit cookies, and CSRF token entropy. Zero network calls.

基于纯 Python 3.12 标准库的离线 CSRF 防护策略审计与请求模拟器，核验 `Origin`、`Referer`、`Sec-Fetch-Site`、`SameSite` Cookie 属性、双提交令牌及令牌熵值，零网络调用。

## Features / 核心功能

- **Origin & Referer Check**: Validate strict origin allowlists, reject `null` origins, and fall back safely to normalized `Referer` origin.
- **Sec-Fetch-Site Evaluation**: Apply browser Fetch Metadata guidance (`same-origin`, `same-site`, `cross-site`, `none`) by HTTP method.
- **SameSite Cookie Audit**: Flag session cookies lacking `SameSite=Lax`/`Strict`, `Secure`, or `HttpOnly` attributes (especially `SameSite=None` without `Secure`).
- **Token Strength Audit**: Check CSRF token length, Shannon entropy, and hex/base64url randomness for synchronizer or double-submit patterns.
- **End-to-End Request Simulation**: Evaluate a complete state-changing HTTP request against your CSRF policy and return `allow`/`block` with layered rationale.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_cookie_flags` | Audit session/CSRF cookie `SameSite`, `Secure`, `HttpOnly` flags / 审计 Cookie 安全属性 |
| `audit_csrf_token` | Evaluate CSRF token length and Shannon entropy / 审计 CSRF 令牌长度与熵值 |
| `check_fetch_metadata` | Check `Sec-Fetch-Site`, `Origin`, and `Referer` rules / 核验 Fetch 元数据与来源头 |
| `simulate_csrf_request` | Simulate browser cross-site request allow/block verdict / 模拟跨站请求拦截裁决 |
| `audit_endpoint_matrix` | Audit multiple mutating endpoints for CSRF coverage / 审计多接口 CSRF 防护覆盖率 |

## CLI Usage / 命令行用法

```bash
python -m src.csrf_origin_audit --list-tools
python -m src.csrf_origin_audit --tool check_fetch_metadata --args '{"method":"POST","sec_fetch_site":"cross-site","origin":"https://evil.test","allowed_origins":["https://app.example.com"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "simulate_csrf_request",
    {
        "method": "POST",
        "origin": "https://app.example.com",
        "sec_fetch_site": "same-origin",
        "allowed_origins": ["https://app.example.com"],
        "header_token": "8kP2mX9qR4vT7wZ1nC5b",
        "cookie_token": "8kP2mX9qR4vT7wZ1nC5b",
    },
)
print(res["ok"], res["result"]["verdict"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
