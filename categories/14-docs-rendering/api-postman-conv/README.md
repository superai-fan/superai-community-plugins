# OpenAPI to Declarative Request Collection / OpenAPI 转接口调试集合编译器

**Plugin ID:** `superai-api-postman-conv`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library converter turning OpenAPI 3.x specifications into declarative, transport-agnostic API call collections: organizes operations into tag folders, resolves local `#/components/schemas/...` references to synthesize sample JSON bodies, exports environment variable placeholders (defaulting to RFC 2606 `https://api.example.com`), and produces Markdown smoke-test checklists.

纯 Python 3.12 标准库实现的 OpenAPI 3.x 调试集合编译器，按标签分组生成声明式接口调用集合 JSON（自动解析本地 Schema 生成示例体），导出安全环境变量占位字典（默认使用 `https://api.example.com`），并渲染 Markdown 冒烟测试检查清单。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `convert_to_collection` | Convert an OpenAPI 3.x spec into a tag-grouped declarative collection JSON. | 将 OpenAPI 3.x 规范编译为按标签分组的声明式调用集合 JSON。 |
| `build_smoke_checklist_markdown` | Render a Markdown smoke-test verification checklist for all operations. | 为所有接口生成带预期状态码与必填参数的 Markdown 冒烟测试清单。 |
| `export_environment_vars` | Extract base URL, path param, and auth placeholders into an env dict. | 提取基础 URL、路径参数与认证占位符为环境变量字典。 |
| `summarize_collection` | Count folders, HTTP methods, and authenticated vs public endpoints. | 统计分组目录、HTTP 方法分布及鉴权/公开接口占比。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_postman_conv --list-tools

python -m src.api_postman_conv --tool summarize_collection --args '{"spec":{"openapi":"3.0.3","info":{"title":"Demo","version":"1.0.0"},"paths":{"/ping":{"get":{"responses":{"200":{"description":"ok"}}}}}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
