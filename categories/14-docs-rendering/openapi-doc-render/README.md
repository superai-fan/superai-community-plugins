# OpenAPI Spec & SDK Doc Renderer / OpenAPI 接口文档与示例渲染器

**Plugin ID:** `superai-openapi-doc-render`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for OpenAPI 3.x specification validation, Markdown and zero-CDN HTML API documentation rendering, typed Python/TypeScript transport-agnostic SDK snippet generation (defaulting to `https://api.example.com`), and breaking-change diffing between two specification versions.

纯 Python 3.12 标准库实现的 OpenAPI 3.x 文档与契约工具集，支持规范校验、Markdown 与零外链 HTML 文档渲染、无耦合 Python/TypeScript 调用示例生成（默认使用安全域名 `https://api.example.com`），以及版本间的破坏性变更对比。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_openapi_spec` | Validate OpenAPI 3.x version, info, paths, parameters, `$ref` targets, and responses. | 校验 OpenAPI 3.x 结构、路径参数匹配、本地 `$ref` 引用与响应定义。 |
| `render_api_docs` | Render OpenAPI specs to structured Markdown or zero-CDN self-contained HTML docs. | 将规范渲染为按标签分组的 Markdown 或零外链独立 HTML 接口文档。 |
| `generate_sdk_snippets` | Generate typed Python and TypeScript client call-spec snippets for endpoints. | 生成 Python 与 TypeScript 类型化调用参数与客户端代码片段。 |
| `diff_openapi_specs` | Detect breaking vs non-breaking changes between old and new OpenAPI specs. | 对比新旧 OpenAPI 规范，识别破坏性变更与兼容新增项。 |

## CLI Usage / 命令行用法

```bash
python -m src.openapi_doc_render --list-tools

python -m src.openapi_doc_render --tool validate_openapi_spec --args '{"spec":{"openapi":"3.0.3","info":{"title":"Demo","version":"1.0.0"},"paths":{"/items":{"get":{"responses":{"200":{"description":"ok"}}}}}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
