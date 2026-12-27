# ASCII Animation & Storyboard Craft (`ascii-cinema-craft`)

**ASCII 动画与终端分镜工坊** — Zero-dependency pure Python 3.12 MCP plugin for compiling ASCII keyframe animations, generating smooth terminal transitions, linting canvases, and exporting storyboards / timing JSON / asciicast v2 text streams.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_transition` | Generate intermediate frames between two ASCII scenes (wipe, fade, scroll, typewriter, dissolve). | 在两帧 ASCII 画面之间生成擦除/淡变/滚动/打字机/溶解转场帧。 |
| `compile_ascii_timeline` | Compile keyframes and transitions into a timed frame timeline with duration metrics. | 编译关键帧与转场配置，输出带时间戳的完整动画帧序列。 |
| `lint_ascii_canvas` | Audit ASCII frames for inconsistent dimensions, unsafe control chars, width overflow, and FPS issues. | 校验画布宽高一致性、非法控制字符、行宽溢出与帧率合理性。 |
| `export_ascii_storyboard` | Export a compiled animation as a printable storyboard, timing JSON, or asciicast v2 NDJSON stream. | 将动画导出为分镜文本、时间轴 JSON 或 asciicast v2 流。 |

## CLI Usage / 命令行用法

```bash
python -m src.ascii_cinema_craft --list-tools
python -m src.ascii_cinema_craft --tool render_transition --args '{"from_frame": "HELLO\nWORLD", "to_frame": "ASCII\nMOVIE", "effect": "wipe", "steps": 4}'
python -m src.ascii_cinema_craft --tool compile_ascii_timeline --args '{"fps": 10, "keyframes": [{"name": "s1", "art": "HI", "duration_ms": 300}, {"name": "s2", "art": "BYE", "duration_ms": 300, "transition": {"effect": "fade", "steps": 3}}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
