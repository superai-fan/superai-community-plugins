# Milestone & Dependency Gantt SVG Renderer / 项目里程碑与甘特图纯 SVG 渲染器

**Plugin ID:** `superai-gantt-timeline-svg`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library project scheduling and Gantt chart engine: validates task DAGs for duplicate IDs, dangling dependencies, and cycles; computes earliest/latest start & finish, total slack, and critical path via CPM; and renders crisp zero-CDN pure-SVG Gantt charts (with progress fills, critical-path highlighting, dependency connectors, diamond milestones, and light/dark themes) plus Mermaid `gantt` syntax.

纯 Python 3.12 标准库实现的项目排期与甘特图渲染引擎，校验任务依赖 DAG 的重复 ID、悬空依赖与循环引用，基于关键路径法（CPM）计算 ES/EF/LS/LF 与浮动时间，渲染支持明暗主题、进度条、关键路径高亮、依赖连线与菱形里程碑的零外链纯 SVG 甘特图及 Mermaid `gantt` 代码。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_project_plan` | Check task IDs, durations, dangling dependencies, and DAG cycles. | 校验任务 ID 唯一性、工期合法性、悬空依赖与循环依赖。 |
| `compute_cpm_schedule` | Compute CPM ES/EF/LS/LF, slack days, and critical-path tasks. | 计算关键路径排期、各任务总浮动时间与关键路径列表。 |
| `render_gantt_svg` | Render a zero-CDN pure-SVG Gantt chart with milestones and themes. | 渲染含里程碑与进度高亮的零外链纯 SVG 甘特图（明暗主题）。 |
| `render_gantt_mermaid` | Emit Mermaid `gantt` diagram markup with concrete ISO dates. | 基于起始日期生成含具体 ISO 日期的 Mermaid `gantt` 文本。 |

## CLI Usage / 命令行用法

```bash
python -m src.gantt_timeline_svg --list-tools

python -m src.gantt_timeline_svg --tool compute_cpm_schedule --args '{"tasks":[{"id":"T1","name":"Design","duration_days":3},{"id":"T2","name":"Build","duration_days":5,"depends_on":["T1"]}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
