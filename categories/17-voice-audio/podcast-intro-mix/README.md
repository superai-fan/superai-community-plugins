# Pure-Python WAV Intro/Outro Ducking Mixer / 纯 Python 音频片头片尾闪避混音器

`superai-podcast-intro-mix` mixes voice tracks with background music beds using sidechain auto-ducking, equal-power crossfades, intro/outro stitching, and soft-knee peak limiting — all in pure Python stdlib (`wave`, `struct`, `math`).

`superai-podcast-intro-mix` 仅依赖 Python 标准库（`wave`、`struct`、`math`），支持人声侧链自动闪避背景音乐、等功率交叉淡化、片头片尾拼接与软拐点峰值限幅。

## Tools / 工具列表

1. **`mix_with_ducking`**: Mix a foreground voice WAV over a looping or truncated music bed WAV, automatically attenuating the music when voice RMS exceeds the detection threshold with smooth attack/release envelopes.
   - 将前景人声与背景音乐混合，在检测到人声时平滑压低音乐音量并支持平滑恢复。
2. **`stitch_intro_outro`**: Stitch optional intro, main episode, and optional outro WAV files with configurable overlap crossfades and peak-safe limiting.
   - 将片头、正片与片尾 WAV 无缝拼接，支持重叠交叉淡化与峰值安全限幅。
3. **`crossfade_wavs`**: Concatenate two WAV files using linear or equal-power cosine/sine crossfade curves.
   - 使用线性或等功率正余弦曲线对两段 WAV 进行交叉淡化拼接。
4. **`apply_soft_limiter`**: Apply a peak-safe tanh soft-knee limiter to prevent clipping at a target ceiling dBFS.
   - 对输入 WAV 应用软拐点限幅器，安全控制峰值不超过目标 ceiling dBFS。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_intro_mix --list-tools
python -m src.podcast_intro_mix --tool mix_with_ducking --args '{"voice_path": "voice.wav", "music_path": "bed.wav", "output_path": "mixed.wav", "duck_db": -14.0}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
