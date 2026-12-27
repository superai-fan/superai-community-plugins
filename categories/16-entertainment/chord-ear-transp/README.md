# Capo, Guitar Tab & Fretboard Voicing Lab (`chord-ear-transp`)

**吉他变调夹指板和弦与六线谱工坊** — Zero-dependency pure Python 3.12 MCP plugin for recommending easy capo equivalents, mapping fretboard notes across alternate tunings (`standard`, `drop_d`, `dadgad`, `open_g`), rendering ASCII chord boxes, and exporting standalone zero-CDN SVG chord diagrams.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `recommend_capo` | Rank capo frets (0..9) maximizing open-friendly chord shapes for a progression. | 为指定和弦进行推荐最易按的变调夹品位与对应指型。 |
| `map_fretboard_notes` | Map target scale/chord notes across frets 0..12 in standard/Drop-D/DADGAD/Open-G tunings. | 在多种调弦模式下输出 0–12 品目标音位指板图。 |
| `render_chord_box` | Render a guitar chord fingering as an ASCII chord diagram with string/fret labels. | 输出带琴弦与品格标注的 ASCII 吉他和弦指型图。 |
| `export_chord_svg` | Export a crisp standalone zero-CDN SVG guitar chord diagram. | 导出零外部 CDN 的矢量 SVG 吉他和弦图。 |

## CLI Usage / 命令行用法

```bash
python -m src.chord_ear_transp --list-tools
python -m src.chord_ear_transp --tool recommend_capo --args '{"chords": ["Bb", "Gm", "Eb", "F"]}'
python -m src.chord_ear_transp --tool render_chord_box --args '{"chord": "G"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
