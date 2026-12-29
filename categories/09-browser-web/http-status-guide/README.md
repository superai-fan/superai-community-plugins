# HTTP Status Semantics Guide / HTTP 状态码语义校验器

Pure-Python 3.12 stdlib HTTP status code reference and REST response-semantics validator.
纯 Python 3.12 标准库 HTTP 状态码参考与 REST 响应语义校验插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 9110 Status Reference**: Explains cacheability, retryability, required headers, body constraints, and common pitfalls for common 1xx-5xx status codes.
  **RFC 9110 状态码解读**：详述 1xx-5xx 常用状态码的缓存性、重试性、必需响应头、响应体约束及常见误用。
- **Response Spec Validation**: Audits individual response objects for missing headers (`Location`, `Allow`, `WWW-Authenticate`, `Retry-After`, `ETag`), illegal bodies on `204`/`304`, and method/status mismatches.
  **响应规范校验**：校验 `Location`、`Allow`、`WWW-Authenticate`、`Retry-After` 等响应头、`204`/`304` 禁带响应体及方法匹配度。
- **Endpoint Matrix Audit**: Reviews full REST endpoint lists for error-envelope consistency, missing error statuses, and safe-method rules.
  **接口矩阵审计**：审查多端点错误信封一致性、缺失错误码与安全方法约束并评分。
- **Scenario Picker & Comparison**: Recommends the right status code for API scenarios and compares pairs like `401` vs `403` or `400` vs `422`.
  **场景推荐与横向对比**：按业务场景推荐标准状态码并对比易混淆状态码差异。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `explain_status_code` | Explain RFC 9110 semantics, headers, retryability, and misuse notes for a status code. |
| `validate_response_spec` | Audit a single HTTP response specification for header, body, and method rules. |
| `audit_api_endpoint_matrix` | Audit a list of REST endpoint specs for semantics and error-envelope consistency. |
| `suggest_status_code` | Recommend the canonical HTTP status code for a named API scenario. |
| `compare_status_codes` | Compare two HTTP status codes side by side. |

## CLI Usage / 命令行用法

```bash
python -m src.http_status_guide --list-tools
python -m src.http_status_guide --tool compare_status_codes --args '{"code_a": 401, "code_b": 403}'
```

## Python API Example / Python 调用示例

```python
from src.http_status_guide import handle_tool

out = handle_tool("explain_status_code", {"status": 429})
print(out["ok"], out["result"]["recommended_headers"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
