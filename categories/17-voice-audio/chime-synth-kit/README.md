# UI Notification Chime & Earcon WAV Forge / UI 提示音与交互音效 WAV 合成套件

`superai-chime-synth-kit` synthesizes crisp UI earcons and notification chimes directly to 16-bit PCM WAV files using pure Python stdlib (`wave`, `struct`, `math`) with ADSR envelopes, harmonic layering, and peak-safe dBFS normalization.

`superai-chime-synth-kit` 仅依赖 Python 标准库（`wave`、`struct`、`math`），合成清脆的 UI 提示音与交互音效 16-bit PCM WAV 文件，支持 ADSR 包络、谐波叠加与峰值归一化。

## Tools / 工具列表

1. **`list_earcon_presets`**: List all built-in UI earcon presets (`success`, `warning`, `error`, `ping`, `boot`, `complete`, `click`, `notify`) with notes and durations.
   - 列出全部内置 UI 音效预设的音符序列与时长参数。
2. **`synthesize_earcon`**: Render a named earcon preset to a 16-bit PCM WAV file with configurable sample rate and peak dBFS ceiling.
   - 将指定预设音效渲染为 16-bit PCM WAV 文件。
3. **`synthesize_earcon_pack`**: Batch-render a set of (or all) presets into a target directory with a JSON manifest summary.
   - 批量合成整套 UI 音效包至目标目录并输出清单摘要。
4. **`synthesize_custom_chime`**: Compose a custom polyphonic chime with explicit ADSR envelope, harmonic overtones, and optional frequency glide.
   - 自定义和弦/音符序列、ADSR 包络、谐波倍率与滑音参数合成专属提示音。

## CLI Usage / 命令行用法

```bash
python -m src.chime_synth_kit --list-tools
python -m src.chime_synth_kit --tool list_earcon_presets --args '{}'
python -m src.chime_synth_kit --tool synthesize_earcon --args '{"preset": "success", "output_path": "success.wav"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
