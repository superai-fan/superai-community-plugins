# Piano & Guitar Chord Voicing SVG Lab / 钢琴吉他和弦排列与指法图工坊

Pure Python 3.12 standard-library MCP plugin (`superai-music-chord-voic`) for generating piano voicings (`close`, `spread`, `drop2`, `shell`, `rootless_a`, `rootless_b`), finding playable standard-tuning guitar shapes, and rendering zero-CDN SVG keyboard and chord-box diagrams.

纯 Python 3.12 标准库实现的钢琴与吉他和弦排列 MCP 插件，支持生成密集/开放/Drop-2/Shell/无根音爵士（A/B）钢琴声部与标准调弦吉他指法，评估跨度并输出零 CDN SVG 键位图与指板图。

## Tools / 工具列表

- `generate_voicings`: Generate all requested piano voicings for any chord symbol with MIDI values, note names, semitone hand span, and comfort rating.
- `get_guitar_shapes`: Look up playable open and barre standard-tuning (`E2 A2 D3 G3 B3 E4`) guitar chord shapes, verifying exact pitch-class matches and fret spans.
- `render_piano_svg`: Render a crisp standalone zero-CDN SVG piano keyboard (`xmlns="http://www.w3.org/2000/svg"`) highlighting the chosen voicing.
- `render_guitar_svg`: Render a crisp standalone zero-CDN SVG guitar chord diagram showing strings, frets, muted/open indicators, and finger dots.

## CLI Usage / 命令行用法

```bash
python -m src.music_chord_voic --list-tools
python -m src.music_chord_voic --tool generate_voicings --args '{"chord": "Dm7", "octave": 3}'
python -m src.music_chord_voic --tool render_piano_svg --args '{"chord": "Cmaj7", "style": "drop2"}'
python -m src.music_chord_voic --tool render_guitar_svg --args '{"chord": "G"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
