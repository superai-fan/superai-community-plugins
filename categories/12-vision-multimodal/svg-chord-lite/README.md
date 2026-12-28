# Sankey-Lite Flow Ribbon SVG Forge / 桑基流向带与比例流图 SVG 生成器

Pure-Python 3.12 stdlib Sankey-lite flow and proportional ribbon diagram SVG generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库轻量桑基图与比例流向带 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-chord-lite>
- License: MIT

## Features / 核心功能

- **Proportional Flow Layout**: Places source, intermediate, and sink nodes into clean columns with smooth cubic-Bezier proportional ribbons.
  **比例流向布局**：自动分配源/中间/目标节点列并绘制平滑贝塞尔流带。
- **Flow Conservation & Leak Audit**: Computes per-node inflow/outflow balances and flags unexpected gains or losses in intermediate nodes.
  **流量守恒审计**：校验中间节点的流入与流出平衡，定位损耗或异常增益。
- **Accessible SVG Output**: Supports `light` and `dark` themes, ARIA labels, `<title>` tooltips, and safe XML escaping.
  **无障碍 SVG**：内置明暗主题、悬停提示与安全 XML 转义。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_flow_summary` | Summarize node inflow/outflow, total volume, and top flows. |
| `compute_sankey_layout` | Compute node columns, heights, and Bezier ribbon coordinates. |
| `render_sankey_svg` | Render an accessible dark/light Sankey-lite ribbon diagram SVG. |
| `detect_flow_leaks` | Detect intermediate nodes with unbalanced inflow vs outflow. |
| `filter_small_flows` | Collapse minor flows below `min_value` into an `Other` edge. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_chord_lite --list-tools
python -m src.svg_chord_lite --tool compute_flow_summary --args '{"flows":[{"source":"Web","target":"Signup","value":60},{"source":"App","target":"Signup","value":40}]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_chord_lite import handle_tool

out = handle_tool("render_sankey_svg", {
    "flows": [
        {"source": "Search", "target": "Landing", "value": 80},
        {"source": "Social", "target": "Landing", "value": 40},
        {"source": "Landing", "target": "Signup", "value": 70},
        {"source": "Landing", "target": "Bounce", "value": 50},
    ],
    "title": "Acquisition Flow",
})
print(out["ok"], out["result"]["node_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
