# ASCII & Unicode Canvas Studio / ASCII/Unicode 终端图表与排版工坊

Pure-Python 3.12 stdlib ASCII and Unicode diagram, table, tree, sparkline, and Gantt timeline renderer with accurate CJK double-width alignment.
纯 Python 3.12 标准库终端图表与排版引擎，内置 CJK 全角双宽精确对齐与宽度预算换行。

- Homepage: <https://superai.fan/plugins/ascii-canvas-studio>
- License: MIT

## Features / 核心功能

- **CJK-Aware Display Width**: Uses `unicodedata.east_asian_width` for exact padding, truncation, and wrapping across mixed Chinese/Japanese/English strings.
  **CJK 双宽对齐**：基于 `unicodedata.east_asian_width` 实现中英文混排的精确填充、截断与换行。
- **Flowcharts & Trees**: Renders horizontal/vertical box flowcharts with Unicode or pure-ASCII borders and clean hierarchical trees.
  **流程图与树视图**：支持横向/纵向方框流程图（Unicode / ASCII 双风格）与层级树渲染。
- **Tables, Bars & Gantt**: Generates aligned tables, Unicode sparklines, progress bars, labeled bar charts, and Gantt timelines with milestone markers.
  **表格、进度条与甘特图**：生成对齐表格、迷你趋势条、进度条、横向柱图及带里程碑的甘特时间轴。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `render_box_flowchart` | Render horizontal or vertical box-and-arrow flowcharts in Unicode or ASCII style. |
| `render_table` | Render CJK-aligned tables with per-column alignment and width wrapping. |
| `render_sparkline_bars` | Render Unicode sparklines, progress bars, and horizontal bar charts. |
| `render_tree` | Render hierarchical trees with branch connectors and optional annotations. |
| `render_gantt` | Render ASCII/Unicode Gantt timeline charts with rulers and milestones. |

## CLI Usage / 命令行用法

```bash
python -m src.ascii_canvas_studio --list-tools
python -m src.ascii_canvas_studio --tool render_box_flowchart --args '{"steps":["采集","清洗","评估"],"direction":"horizontal"}'
```

## Python API Example / Python 调用示例

```python
from src.ascii_canvas_studio import handle_tool

out = handle_tool("render_table", {
    "headers": ["模块", "状态", "耗时"],
    "rows": [["解析器", "PASS", "12ms"], ["渲染器", "PASS", "8ms"]],
    "alignments": ["left", "center", "right"],
})
print(out["result"]["text"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
