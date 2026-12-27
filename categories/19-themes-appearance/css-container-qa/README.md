# CSS Container-Query & Breakpoint Auditor (`superai-css-container-qa`)

Pure Python 3.12 stdlib parser and auditor for CSS `@container` and `@media` responsive width rules.

纯 Python 3.12 标准库实现的 CSS 容器查询与断点覆盖审计器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_responsive_css` | Audit CSS `@container` and `@media` rules for missing `container-type`, contradictions, overlaps, and gaps. |
| `audit_breakpoint_list` | Inspect a list of explicit pixel breakpoints for tight spacing, overlaps, or missing mobile/desktop tiers. |
| `extract_queries` | Extract normalized `@container` and `@media` width intervals in pixels (`px`, `rem`, `em`). |
| `build_coverage_map` | Evaluate which responsive rules apply at standard sample widths (`360`–`1440px`). |

## CLI Usage / 命令行用法

```bash
python -m src.css_container_qa --list-tools

python -m src.css_container_qa --tool audit_responsive_css --args '{"css": ".card { container-type: inline-size; } @container (min-width: 480px) { .body { display: flex; } }"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
