# Concept Map & Knowledge Graph SVG Builder / 概念关系图谱与术语连线纯 SVG 引擎

**Plugin ID:** `superai-doc-glossary-svg`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library concept-map and glossary graph engine: validates concept nodes and labeled edges for duplicates, dangling links, and isolated terms; computes clean deterministic layered layouts grouped by domain/layer; renders crisp zero-CDN pure-SVG concept maps with color-coded group legends and edge labels in light/dark themes; and exports Mermaid `flowchart` markup.

纯 Python 3.12 标准库实现的概念关系图谱与术语连线引擎，校验概念节点与关系连线的重复 ID、悬空引用与孤立术语，计算确定性分层布局，渲染带分组图例与连线标签的零外链纯 SVG 概念图谱（明暗双主题），并支持导出 Mermaid `flowchart`。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_concept_map` | Validate concept nodes, groups, dangling edges, and isolated terms. | 校验概念节点唯一性、悬空连线与孤立术语节点。 |
| `compute_concept_layout` | Compute deterministic layered `(x, y)` coordinates grouped by domain. | 按分层与拓扑度计算确定性概念节点坐标与画布尺寸。 |
| `render_concept_map_svg` | Render a zero-CDN pure-SVG concept map with legends and edge labels. | 渲染含分组图例与关系标签的零外链纯 SVG 概念图谱。 |
| `render_concept_map_mermaid` | Export the concept map as a styled Mermaid `flowchart`. | 将概念图谱导出为带分组着色的 Mermaid 流程图。 |

## CLI Usage / 命令行用法

```bash
python -m src.doc_glossary_svg --list-tools

python -m src.doc_glossary_svg --tool render_concept_map_svg --args '{"concepts":[{"id":"a","label":"API","group":"core"},{"id":"b","label":"Token","group":"auth"}],"edges":[{"from":"a","to":"b","relation":"verifies"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
