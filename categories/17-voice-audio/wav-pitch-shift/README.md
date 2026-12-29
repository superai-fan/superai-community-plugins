# Pure-Python WAV Resample & Speed Lab / 纯 Python WAV 变速重采样与音高实验室

`superai-wav-pitch-shift` converts PCM WAV sample rates and applies varispeed/semitone shifts using linear or Catmull-Rom cubic interpolation in pure Python stdlib (`wave`, `struct`, `math`).

`superai-wav-pitch-shift` 仅依赖 Python 标准库（`wave`、`struct`、`math`），支持线性与三次 Catmull-Rom 插值实现 WAV 采样率转换、变速播放与半音移调，并内置防削波检查。

## Tools / 工具列表

1. **`resample_wav`**: Convert an input WAV to a new sample rate (`48000`, `44100`, `22050`, `16000`, `8000`, etc.) preserving duration.
   - 保持音频时长将 WAV 转换至目标采样率。
2. **`change_wav_speed`**: Scale playback speed (`0.25x` to `4.0x`) using varispeed resampling while keeping the original sample rate header.
   - 保持原采样率头信息进行无级变速变调缩放。
3. **`shift_wav_semitones`**: Shift pitch/tempo by `semitones` (`-12` to `+12` or wider) via `2**(semitones/12)` resampling ratio.
   - 按半音数（`2**(n/12)`）执行音频移调重采样。
4. **`preview_resample_stats`**: Calculate output frame count, duration, file-size ratio, and pitch delta without writing a file.
   - 预估重采样或变速后的帧数、时长、体积比例与音高偏移量。

## CLI Usage / 命令行用法

```bash
python -m src.wav_pitch_shift --list-tools
python -m src.wav_pitch_shift --tool resample_wav --args '{"input_path": "in.wav", "output_path": "out16k.wav", "target_rate": 16000}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
