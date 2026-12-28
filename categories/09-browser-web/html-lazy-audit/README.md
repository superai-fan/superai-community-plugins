# HTML Critical Path & Lazy Auditor / HTML 关键路径与懒加载审计器

Pure-Python 3.12 stdlib HTML critical-rendering-path and lazy-loading auditor powered by `html.parser`.
纯 Python 3.12 标准库 HTML 关键渲染路径与懒加载审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Render-Blocking Detection**: Scans `<head>` to identify parser-blocking code tags lacking `defer`/`async`/`type="module"` and blocking stylesheets.
  **阻塞渲染检测**：扫描 `<head>` 中缺失 `defer`/`async`/`type="module"` 的同步代码标签与阻塞样式表。
- **Lazy-Loading & `fetchpriority` Check**: Flags hero images mistakenly set to `loading="lazy"`, below-the-fold media lacking lazy-loading, and missing `fetchpriority="high"`.
  **懒加载与优先级审查**：检测首屏主图误设懒加载、非首屏媒体缺失懒加载及 `fetchpriority` 缺失。
- **Fix Suggestions**: Outputs concrete non-blocking rewrites for flagged resources.
  **优化改写建议**：为阻塞资源输出非阻塞加载改写方案。
- **Before/After CRP Diff**: Compares two HTML snapshots to verify reduced render-blocking counts and score improvement.
  **优化前后对比**：对比两份 HTML 快照，量化阻塞项下降与评分提升。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_crp_nodes` | Extract `<head>` blocking candidates and media/frame lazy-loading attributes. |
| `audit_critical_path` | Audit render-blocking head assets, hero lazy-load bugs, and `fetchpriority` hints. |
| `suggest_nonblocking_fixes` | Produce actionable non-blocking attribute recommendations for flagged assets. |
| `compare_crp_snapshots` | Compare baseline and candidate HTML for render-blocking count and score delta. |
| `crp_summary` | Return compact CRP metrics (blocking count, deferred count, lazy media count). |

## CLI Usage / 命令行用法

```bash
python -m src.html_lazy_audit --list-tools
python -m src.html_lazy_audit --tool crp_summary --args '{"html": "<html><head><link rel=\"stylesheet\" href=\"/a.css\" /></head></html>"}'
```

## Python API Example / Python 调用示例

```python
from src.html_lazy_audit import handle_tool

out = handle_tool("audit_critical_path", {"html": '<html><head><link rel="stylesheet" href="/a.css" /></head><body><img src="/hero.webp" fetchpriority="high" /></body></html>'})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
