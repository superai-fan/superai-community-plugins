# C4 Architecture Model to Mermaid & SVG / C4 架构模型转 Mermaid 与 SVG 渲染器

**Plugin ID:** `superai-arch-c4-diagram`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library renderer and validator for C4 architecture models (`person`, `system`, `container`, `component`, `database`, `external_system`): checks duplicate IDs, dangling relationships, orphan nodes, boundary parent cycles, and missing technology/description metadata; compiles models to Mermaid `flowchart` diagrams with subgraphs or zero-CDN pure-SVG architecture diagrams in light/dark themes.

纯 Python 3.12 标准库实现的 C4 架构模型校验与渲染工具，支持校验重复 ID、悬空连线、孤立节点、边界循环嵌套及技术栈/描述缺失，并可将模型编译为带边界子图的 Mermaid `flowchart` 图或支持明暗主题的零外链纯 SVG 架构图。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_c4_model` | Validate nodes, boundaries, dangling relations, orphans, and metadata. | 校验节点、边界循环、悬空连线、孤立节点与缺失说明/技术栈。 |
| `render_c4_mermaid` | Render a C4 model as a Mermaid `flowchart` with boundary subgraphs. | 将 C4 架构模型渲染为带边界子图的 Mermaid 流程图。 |
| `render_c4_svg` | Render a zero-CDN pure-SVG C4 architecture diagram (light/dark). | 渲染支持明暗主题的零外链纯 SVG C4 架构图。 |
| `summarize_c4_inventory` | Produce a concise Markdown element and relationship inventory table. | 输出结构化的 Markdown 架构元素与调用关系清单表。 |

## CLI Usage / 命令行用法

```bash
python -m src.arch_c4_diagram --list-tools

python -m src.arch_c4_diagram --tool validate_c4_model --args '{"model":{"title":"Shop","elements":[{"id":"u1","name":"User","kind":"person","description":"Shopper"}],"relations":[]}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
