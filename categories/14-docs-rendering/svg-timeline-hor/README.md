# Horizontal Product Roadmap SVG Renderer (`svg-timeline-hor`)

**产品路线图与版本里程碑横向 SVG 渲染器** — Pure Python 3.12 stdlib engine compiling multi-quarter/multi-lane roadmap specs with bars and diamond milestones into crisp zero-CDN horizontal SVG diagrams and Markdown summaries.

## MCP Tools

- `validate_roadmap`: validates quarter labels, item start/end spans, milestone positions, and status tags.
- `render_roadmap_svg`: generates a horizontal light/dark pure-SVG roadmap with quarter gridlines, lane bars, milestone diamonds, and legends.
- `render_roadmap_markdown`: emits a Markdown roadmap table grouped by swimlane with statuses and target quarters.
- `summarize_roadmap`: computes status distribution, lane load, and milestone counts.

## CLI Usage

```bash
python -m src.svg_timeline_hor --list-tools
python -m src.svg_timeline_hor --tool summarize_roadmap --args '{"roadmap": {"quarters": ["Q1", "Q2"], "lanes": [{"name": "Core", "items": [{"title": "v1.0", "start": 0, "end": 1, "status": "done"}]}]}}'
```

## 中文说明

纯 Python 标准库横向产品路线图 SVG 渲染器，支持多泳道、多季度时间网格、菱形里程碑、状态色标及暗亮双主题输出。
