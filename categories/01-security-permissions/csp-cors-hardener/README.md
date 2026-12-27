# CSP & CORS Security Hardener / CSP 与 CORS 安全加固器

Pure-Python 3.12 stdlib HTTP security header, CSP, and CORS policy analyzer and hardener.
纯 Python 3.12 标准库 HTTP 安全响应头、CSP 与 CORS 策略分析及加固插件。

- Homepage: <https://superai.fan/plugins/csp-cors-hardener>
- License: MIT

## Features / 核心功能

- **CSP Directive Parser**: Parses `Content-Security-Policy` headers, detects duplicate/unknown directives, and resolves effective fallback sources.
  **CSP 指令解析**：解析 CSP 响应头，识别重复/未知指令并计算回退生效策略。
- **Security Header Scoring**: Evaluates XSS, clickjacking, MIME-sniffing, HSTS, Referrer-Policy, Permissions-Policy, and COOP/COEP posture with an A+ to F grade.
  **响应头风险评分**：评估 XSS、点击劫持、MIME 嗅探、HSTS 与隔离策略，给出 0-100 评分与等级。
- **CORS Risk Audit**: Flags wildcard `*` with credentials, reflected origins, `null` origin allowances, missing `Vary: Origin`, and overly permissive methods/headers.
  **CORS 跨域审计**：识别通配符与凭据危险组合、任意源反射、`null` 源放行与缺少 `Vary: Origin`。
- **Hardened Presets & Diff**: Generates hardened header bundles for `spa`, `api`, `static`, and `docs`, and compares before/after security posture.
  **多场景加固与对比**：支持 `spa`/`api`/`static`/`docs` 加固模板生成，并对比加固前后差异。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_csp` | Parse raw CSP header into normalized directives and effective fallbacks. |
| `analyze_headers` | Score HTTP response headers across XSS, clickjacking, MIME, HSTS, and CORS. |
| `check_cors` | Audit CORS headers against credential, origin, method, and header rules. |
| `generate_hardened_headers` | Generate hardened headers for `spa`, `api`, `static`, or `docs` presets. |
| `compare_policies` | Compare before/after header maps for score delta, regressions, and directive drift. |

## CLI Usage / 命令行用法

```bash
python -m src.csp_cors_hardener --list-tools
python -m src.csp_cors_hardener --tool generate_hardened_headers --args '{"preset": "api"}'
```

## Python API Example / Python 调用示例

```python
from src.csp_cors_hardener import handle_tool

out = handle_tool("generate_hardened_headers", {"preset": "spa", "allowed_origins": ["https://app.example.com"]})
print(out["ok"], out["result"]["headers"]["X-Content-Type-Options"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
