# YAML Config to Reference Docs Generator / YAML 配置转参考文档生成器

**Plugin ID:** `superai-yaml-doc-schema`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library generator turning comment-annotated YAML configuration templates into clean reference documentation: extracts nested dot-paths, inferred types, default values, `#` doc comments, and `ENV_VAR` mappings; renders grouped Markdown tables, zero-CDN self-contained HTML reference pages, and annotated `env.example` templates.

纯 Python 3.12 标准库实现的 YAML 配置文档生成器，自动解析嵌套配置项、推断类型、默认值与 `#` 注释说明，映射环境变量名，输出分组 Markdown 参考表、零外链 HTML 文档页以及带注释的 `env.example` 模板。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_annotated_yaml` | Parse YAML-subset config text with doc comments into flat key entries. | 解析带注释的 YAML 子集配置并提取扁平键路径、默认值与说明。 |
| `render_config_markdown` | Render grouped Markdown configuration reference tables. | 按顶级模块分组渲染 Markdown 配置参考文档表格。 |
| `render_config_html` | Render a zero-CDN self-contained HTML configuration reference page. | 渲染含类型徽章与环境变量标识的零外链 HTML 配置文档。 |
| `generate_env_template` | Emit a commented `env.example` mapping template from YAML config. | 从 YAML 配置生成带说明注释的 `env.example` 环境变量模板。 |

## CLI Usage / 命令行用法

```bash
python -m src.yaml_doc_schema --list-tools

python -m src.yaml_doc_schema --tool render_config_markdown --args '{"yaml_text":"server:\n  # HTTP listen port\n  port: 8080\n  debug: false"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
