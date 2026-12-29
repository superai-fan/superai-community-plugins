# Team & Service Ownership Tree SVG Engine / 组织与服务归属树状图纯 SVG 引擎

**Plugin ID:** `superai-svg-org-chart-gen`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library hierarchical tree layout and SVG rendering engine for team org charts and service-ownership diagrams: computes tidy leaf-packed coordinates with orthogonal connectors, audits tree depth, span of control, duplicate IDs, and missing roles, renders crisp zero-CDN pure-SVG charts in light/dark themes, and exports indented Markdown outlines.

纯 Python 3.12 标准库实现的组织架构与服务归属树状图引擎，自动计算防重叠的层级树坐标与正交连线，审计层级深度、管理幅度与角色缺失，渲染支持明暗主题的零外链纯 SVG 树状图，并导出缩进 Markdown 目录大纲。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_tree_layout` | Compute non-overlapping `(x, y)` node coordinates and subtree sizes. | 计算无重叠层级树节点坐标、深度与子树节点总数。 |
| `audit_org_tree` | Audit tree depth, span-of-control bounds, duplicate IDs, and missing roles. | 审计树深度、管理幅度异常、重复节点 ID 与缺失角色。 |
| `render_org_chart_svg` | Render a zero-CDN pure-SVG org/ownership tree chart (light/dark). | 渲染含明暗主题与正交连线的零外链纯 SVG 组织树状图。 |
| `render_org_markdown` | Render an indented Markdown outline with subtree counts. | 渲染含下属计数与角色说明的缩进 Markdown 大纲。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_org_chart_gen --list-tools

python -m src.svg_org_chart_gen --tool render_org_chart_svg --args '{"root":{"id":"eng","name":"Engineering","role":"VP","children":[{"id":"core","name":"Core API","role":"Lead"}]}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
