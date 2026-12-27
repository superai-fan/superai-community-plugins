# Mermaid SVG Renderer / Mermaid SVG 渲染器

Pure-Python 3.12 standard-library Mermaid subset parser and standalone vector SVG renderer with automatic layered layout and theme presets (`light`, `dark`, `ocean`).

纯 Python 3.12 标准库实现的 Mermaid 子集解析器与矢量 SVG 渲染器，支持 `flowchart LR/TD` 与 `sequenceDiagram`，内置自动布局与主题配色。

## Features / 核心特性

- **Flowchart Parsing & Layout**: Supports `flowchart LR`, `flowchart TD` (`TB`), node labels (`A[Label]`, `B(Round)`, `C{Decision}`), and directed edges with optional labels (`A -->|ok| B`).
- **Sequence Diagrams**: Supports `participant`, `actor`, and message arrows (`->>`, `-->`, `->`).
- **Standalone SVG Output**: Produces clean, escaped vector SVG with arrowheads, rounded nodes, lifelines, and `light` / `dark` / `ocean` themes.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `parse_mermaid` | Parse a Mermaid flowchart or sequence diagram into structured nodes, edges, or messages. |
| `render_mermaid_svg` | Render a Mermaid flowchart or sequence diagram into standalone vector SVG. |

## CLI Usage / 命令行用法

```bash
python src/mermaid_svg_render.py --list-tools
python src/mermaid_svg_render.py --tool render_mermaid_svg --args '{"source": "flowchart LR\nA[Input] --> B[Output]"}'
```

## Python API Example / Python 调用示例

```python
from mermaid_svg_render import handle_tool

res = handle_tool("render_mermaid_svg", {"source": "flowchart TD\nA[Start] --> B[End]", "theme": "dark"})
assert res["ok"]
print(res["result"]["svg"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
