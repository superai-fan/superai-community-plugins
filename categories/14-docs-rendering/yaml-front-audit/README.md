# Docs Frontmatter & Metadata Schema Linter / 文档 Frontmatter 元数据规范审计器

**Plugin ID:** `superai-yaml-front-audit`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library frontmatter parser and documentation metadata linter (no PyYAML required): parses YAML-subset frontmatter blocks (scalars, inline/block lists, nested maps), validates required keys, field types, ISO dates, enums, and tag bounds, detects duplicate slugs and inconsistent tag casing across doc sets, and emits normalized index JSON with tag/status distributions.

纯 Python 3.12 标准库实现的文档前置元数据解析与审计工具（无需 PyYAML），支持解析标量、行内/块级列表与简单嵌套字典，校验必填字段、类型、ISO 日期、枚举值与标签范围，检测跨文档重复 slug 与大小写不一致标签，并导出规范化索引 JSON。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_yaml_frontmatter` | Parse YAML-subset frontmatter from Markdown and flag syntax warnings. | 解析 Markdown 的 YAML 子集前置元数据并报告语法警告。 |
| `validate_frontmatter_schema` | Validate a document's frontmatter against required fields, types, and rules. | 按必填项、类型、日期与标签规则校验单篇文档元数据。 |
| `audit_docs_metadata` | Batch-audit docs for schema errors, duplicate slugs, and tag inconsistencies. | 批量审计多篇文档的重复 slug、草稿状态与标签一致性。 |
| `build_metadata_index` | Emit a normalized sorted index JSON with tag and status statistics. | 生成含标签分布与发布状态统计的规范化索引 JSON。 |

## CLI Usage / 命令行用法

```bash
python -m src.yaml_front_audit --list-tools

python -m src.yaml_front_audit --tool parse_yaml_frontmatter --args '{"markdown":"---\ntitle: Hello\ndate: 2026-12-26\ntags: [docs, guide]\n---\nBody text."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
