# Circle of Fifths, Modulation & Key Lab / 五度圈调号关系与转调桥梁工坊

Pure Python 3.12 standard-library MCP plugin (`superai-music-circle-5th`) for key-signature lookup, relative/parallel/neighbor relationships, pivot-chord modulation paths, and standalone zero-CDN SVG Circle-of-Fifths diagrams.

纯 Python 3.12 标准库实现的五度圈与转调规划 MCP 插件，支持调号升降音查询、关系/同名/近关系调分析、中介和弦与副属和弦转调路径生成，以及零外部 CDN 的 SVG 五度圈轮盘渲染。

## Tools / 工具列表

- `inspect_key`: Show sharp/flat key signature, accidentals, relative & parallel keys, Circle-of-Fifths neighbors, scale notes, and diatonic triads.
- `compute_key_distance`: Measure Circle-of-Fifths step distance (0–6), shared pitch classes, and common pivot chords between two keys.
- `find_modulation_path`: Produce pivot-chord, secondary-dominant (`V7/I`), and stepped Circle-of-Fifths modulation bridges from source key to target key.
- `render_circle_svg`: Render a crisp standalone zero-CDN SVG Circle-of-Fifths wheel (`xmlns="http://www.w3.org/2000/svg"`) highlighting optional source and target keys.

## CLI Usage / 命令行用法

```bash
python -m src.music_circle_5th --list-tools
python -m src.music_circle_5th --tool inspect_key --args '{"key": "G"}'
python -m src.music_circle_5th --tool compute_key_distance --args '{"from_key": "C", "to_key": "D"}'
python -m src.music_circle_5th --tool find_modulation_path --args '{"from_key": "C", "to_key": "A"}'
python -m src.music_circle_5th --tool render_circle_svg --args '{"highlight_from": "C", "highlight_to": "G"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
