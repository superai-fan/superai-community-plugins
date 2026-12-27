# REST Endpoint & Response Diff Doc Builder / REST 接口响应差异与迁移指南生成器

**Plugin ID:** `superai-api-changelog-diff`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library diffing and documentation generator for REST endpoint contracts: compares baseline vs target JSON endpoint catalogs (`method`, `path`, `req_fields`, `response_fields`, `status_codes`, `deprecated`), flags breaking removals and type shifts, recommends SemVer bumps (`major`/`minor`/`patch`), and renders customer-ready migration guides in Markdown or zero-CDN HTML.

纯 Python 3.12 标准库实现的 REST 接口变更对比与迁移指南生成器，比对新旧接口路由与响应字段契约，识别破坏性字段删除、类型变化、新增必填项与状态码移除，给出 SemVer 升版建议，并渲染中英文 Markdown 或零外链 HTML 迁移文档。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_api_catalogs` | Compare old and new REST endpoint catalogs for breaking and additive diffs. | 对比新旧 REST 接口契约目录，输出破坏性与兼容性变更。 |
| `classify_semver_bump` | Recommend a `major`, `minor`, or `patch` bump with justification. | 根据接口差异结果推荐 `major`/`minor`/`patch` 版本升级。 |
| `render_migration_guide_markdown` | Render a bilingual customer migration guide as Markdown. | 生成面向调用方的双语 Markdown 接口迁移指南。 |
| `render_migration_guide_html` | Render a zero-CDN self-contained HTML migration guide page. | 渲染含 KPI 卡片与严重度徽章的零外链 HTML 迁移指南。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_changelog_diff --list-tools

python -m src.api_changelog_diff --tool classify_semver_bump --args '{"old_endpoints":[{"method":"GET","path":"/items","response_fields":{"id":"string"}}],"new_endpoints":[{"method":"GET","path":"/items","response_fields":{"id":"integer"}}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
