# Focus Soundscape Synth / 专注环境音合成器

Pure Python 3.12 stdlib plugin for designing and synthesizing ambient focus soundscapes combining white/pink/brown noise layers and soft chord drones using `wave`, `struct`, and `math`.

纯 Python 3.12 标准库插件，基于 `wave`、`struct`、`math` 程序化合成白噪音、粉红噪音、棕噪音与柔和和弦铺底专注环境音。

## Features / 核心特性

- **Noise Layers**: Deterministic seeded white, pink (Voss-inspired filter), and brown (integrated) noise generators.
- **Soft Chord Drones**: Warm sinusoidal/detuned chord beds with gentle fade-in/out envelopes and optional breathing modulation.
- **In-Memory or File WAV Output**: Returns base64-encoded 16-bit PCM WAV bytes with RMS dBFS & peak metrics, or writes to an explicit caller-supplied `.wav` path.
- **Built-in Presets**: `deep-focus`, `rain-cafe`, `night-coding`, and `zen-garden`.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `list_presets` | List built-in soundscape presets, noise types, and chord beds. |
| `design_soundscape` | Build a validated soundscape mix specification JSON from a preset or custom parameters. |
| `synthesize_wav` | Render a soundscape spec to 16-bit mono PCM WAV (base64 in memory or explicit `.wav` path). |

## CLI Usage / 命令行用法

```bash
python -m src.focus_soundscape --list-tools
python -m src.focus_soundscape --tool list_presets --args '{}'
```

## Links & License

- Homepage: https://superai.fan/plugins/focus-soundscape
- Community: https://github.com/superai-fan
- License: MIT
