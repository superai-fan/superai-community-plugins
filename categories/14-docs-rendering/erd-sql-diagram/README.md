# SQL DDL to Mermaid & SVG ER Diagrammer / SQL 建表语句转 ER 图渲染器

**Plugin ID:** `superai-erd-sql-diagram`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library database diagrammer: parses `CREATE TABLE` SQL DDL (columns, types, `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `NOT NULL`, `REFERENCES`), audits referential integrity and missing primary keys, emits Mermaid `erDiagram` markup, and renders crisp zero-CDN pure-SVG entity-relationship diagrams in light or dark themes.

纯 Python 3.12 标准库实现的 SQL 建表语句转 ER 图工具，支持解析主键、外键、唯一与非空约束，校验外键目标表/列是否存在及缺失主键告警，输出 Mermaid `erDiagram` 代码，并渲染支持明暗主题的零外链纯 SVG 实体关系图。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_sql_ddl` | Parse SQL `CREATE TABLE` statements into structured tables, columns, and FKs. | 解析 SQL 建表语句为结构化表、字段与外键关系。 |
| `validate_sql_schema` | Validate foreign-key targets, primary keys, and duplicate table/column names. | 校验外键引用目标、缺失主键与重复表/列名。 |
| `render_mermaid_erd` | Render parsed schema relationships as Mermaid `erDiagram` text. | 将表结构与外键关系渲染为 Mermaid `erDiagram` 文本。 |
| `render_svg_erd` | Render a zero-CDN pure-SVG entity-relationship diagram (light/dark). | 渲染支持明暗主题的零外链纯 SVG 实体关系图。 |

## CLI Usage / 命令行用法

```bash
python -m src.erd_sql_diagram --list-tools

python -m src.erd_sql_diagram --tool render_mermaid_erd --args '{"sql":"CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(120) NOT NULL UNIQUE);"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
