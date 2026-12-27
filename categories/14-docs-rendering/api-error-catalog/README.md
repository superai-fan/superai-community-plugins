# Structured API Error Code & Doc Generator / 接口错误码规范与文档生成器

**Plugin ID:** `superai-api-error-catalog`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for RFC 9457 Problem Details API error catalogs: validates status codes, unique symbolic/numeric error codes, retryability flags, and bilingual descriptions; builds compliant RFC 9457 JSON payload examples (using safe `https://api.example.com` type URIs); and renders bilingual troubleshooting tables as Markdown or zero-CDN self-contained HTML.

纯 Python 3.12 标准库实现的 RFC 9457 接口错误码文档工具，支持校验 HTTP 状态码范围、错误码唯一性与冲突、重试标识与双语说明完整性，生成标准 Problem Details JSON 示例（默认使用安全域名 `https://api.example.com`），并输出中英文排障 Markdown 或零外链 HTML 参考页面。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_error_catalog` | Validate RFC 9457 fields, HTTP statuses, code uniqueness, and bilingual text. | 校验错误码字段完整性、HTTP 状态码范围与重复冲突。 |
| `build_problem_details` | Render an RFC 9457 `application/problem+json` response payload for a code. | 按错误码生成标准 RFC 9457 Problem Details JSON 响应示例。 |
| `render_catalog_markdown` | Render bilingual EN/ZH troubleshooting tables grouped by HTTP status class. | 按 HTTP 状态类别渲染中英文排障 Markdown 文档表格。 |
| `render_catalog_html` | Render a zero-CDN self-contained HTML error reference page. | 渲染含状态分布与重试徽章的零外链 HTML 错误码参考页。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_error_catalog --list-tools

python -m src.api_error_catalog --tool validate_error_catalog --args '{"errors":[{"code":"AUTH_EXPIRED","http_status":401,"title_en":"Token expired","title_zh":"令牌已过期","retryable":false}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
