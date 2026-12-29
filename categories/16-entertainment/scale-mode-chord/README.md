# Modal Interchange & Chord Substitution Lab (`scale-mode-chord`)

**调式互换与爵士代理和弦编配工坊** — Zero-dependency pure Python 3.12 MCP plugin for tritone substitutions (verifying shared guide tones 3rd/7th), secondary dominants, borrowed modal-interchange chords, and chord progression reharmonization suggestions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `get_tritone_substitution` | Compute the tritone sub (`bII7`) of a dominant 7th chord and verify shared guide tones. | 计算属七和弦的三全音替代并验证交换的三音与七音。 |
| `list_secondary_dominants` | List all secondary dominants (`V7/ii` .. `V7/vi`) and optional tritone subs for a major key. | 列出大调全部副属和弦及对应的三全音替代方案。 |
| `get_borrowed_chords` | Return modal-interchange chords borrowed from parallel Aeolian, Dorian, Lydian, or Mixolydian. | 返回从平行自然小调、多利亚、利底亚等借用的互换和弦。 |
| `suggest_reharmonization` | Annotate a chord progression with drop-in tritone, secondary dominant, and modal swaps. | 为输入和弦进行提供副属、三全音与借用和弦重配建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.scale_mode_chord --list-tools
python -m src.scale_mode_chord --tool get_tritone_substitution --args '{"chord": "G7"}'
python -m src.scale_mode_chord --tool suggest_reharmonization --args '{"key": "C", "chords": ["Dm7", "G7", "Cmaj7"]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
