# Media Storyboarder / 媒体分镜规划器

Pure-Python 3.12 standard-library script-to-storyboard planner that parses scene headings and dialogue, computes shot durations and aspect-ratio framing, estimates pacing metrics, and exports JSON, Markdown, and SVG storyboard grids.

纯 Python 3.12 标准库实现的脚本分镜规划器：解析场景与对白，计算镜头时长与画幅构图，评估节奏指标，并导出 JSON/Markdown/SVG 分镜表。

## Features / 核心特性

- **Script Parsing (`plan_storyboard`)**: Parses scene headers (`# Scene`, `INT./EXT.`, `场景`) and speaker dialogue lines (`HOST: ...`) into timed shots with framing suggestions (`wide`, `medium`, `close-up`).
- **Pacing Metrics**: Computes total duration, average shot length (ASL), dialogue word/character rate, and pacing label (`brisk`, `balanced`, `contemplative`).
- **Multi-Format Export (`export_storyboard`)**: Exports clean `json`, `markdown`, or standalone vector `svg` storyboard grids respecting `16:9`, `9:16`, `4:3`, or `1:1` aspect ratios.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `plan_storyboard` | Parse a script into structured storyboard shots with timing and pacing metrics. |
| `export_storyboard` | Export a storyboard plan as JSON, Markdown table, or standalone SVG grid. |

## CLI Usage / 命令行用法

```bash
python src/media_storyboarder.py --list-tools
python src/media_storyboarder.py --tool plan_storyboard --args '{"script": "# Intro\nHOST: Welcome to our product tour."}'
```

## Python API Example / Python 调用示例

```python
from media_storyboarder import handle_tool

res = handle_tool("export_storyboard", {"script": "# Demo\nHOST: Hello world.", "format": "svg", "aspect_ratio": "16:9"})
assert res["ok"]
print(res["result"]["content"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
