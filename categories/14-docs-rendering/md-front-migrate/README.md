# Static-Site Frontmatter Schema Migrator / 静态站点文档元数据批量迁移器

**Plugin ID:** `superai-md-front-migrate`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library migration engine for Markdown frontmatter across static-site generators (`hugo`, `astro`, `docusaurus`, `vitepress`): remaps canonical fields (`date`/`pubDate`, `summary`/`description`, `weight`/`sidebar_position`/`order`, `aliases`/`redirect_from`, `draft`), renders clean YAML frontmatter blocks, produces dry-run unified diffs, validates target requirements, and runs batch migrations.

纯 Python 3.12 标准库实现的静态站点文档前置元数据迁移器，支持在 `hugo`、`astro`、`docusaurus` 与 `vitepress` 四种规范间映射字段、输出干跑 unified diff 差异预览、校验目标规范必填项以及执行批量迁移统计。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `list_schema_mappings` | Inspect canonical field mappings between source and target site generators. | 查看源与目标静态站点之间的规范字段映射关系矩阵。 |
| `migrate_frontmatter` | Migrate one Markdown document's frontmatter with unified dry-run diff. | 迁移单篇 Markdown 文档的前置元数据并返回差异预览。 |
| `batch_migrate_docs` | Batch-migrate multiple `{path, markdown}` docs with summary stats. | 批量迁移多篇文档并输出字段重命名统计汇总。 |
| `validate_target_frontmatter` | Validate frontmatter conformance for Hugo, Astro, Docusaurus, or VitePress. | 校验前置元数据是否符合目标静态站点的必填字段要求。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_front_migrate --list-tools

python -m src.md_front_migrate --tool migrate_frontmatter --args '{"source":"hugo","target":"docusaurus","markdown":"---\ntitle: Guide\nweight: 2\nsummary: Quick intro\n---\nBody."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
