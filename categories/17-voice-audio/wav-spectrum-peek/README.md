# Pure-Python DFT Audio Spectrum & Pitch Lab / 纯 Python 音频频谱与基频分析实验室

`superai-wav-spectrum-peek` performs offline Hann-windowed FFT/DFT spectral analysis, 7-band energy distribution, pitch estimation, ASCII spectrum plotting, and pairwise spectral comparison on PCM WAV files using pure Python stdlib (`wave`, `struct`, `math`, `cmath`).

`superai-wav-spectrum-peek` 仅依赖 Python 标准库，对 PCM WAV 文件离线执行汉宁窗 FFT/DFT 频谱分析、七频段能量分布、基频估算、ASCII 频谱图绘制与双音频频谱对比。

## Tools / 工具列表

1. **`analyze_wav_spectrum`**: Compute 7-band energy distribution (`sub_bass` through `air`), spectral centroid, rolloff (85%), flatness, and dominant frequency peaks with musical note names.
   - 计算七频段能量分布（超低频至空气感）、频谱质心、85% 滚降频率、平坦度及主峰频率与音名。
2. **`estimate_wav_pitch`**: Estimate fundamental frequency via both FFT dominant peak and zero-crossing rate (ZCR) pitch proxy, mapped to nearest MIDI note and cents offset.
   - 通过 FFT 主峰与过零率（ZCR）双重估算基频，并映射至最近音名与音分偏差。
3. **`render_ascii_spectrum`**: Render a compact multi-line ASCII bar chart across the 7 frequency bands (or log-spaced bins).
   - 输出紧凑直观的七频段或对数分箱 ASCII 频谱柱状图。
4. **`compare_wav_spectra`**: Compare two WAV files across 7 bands, centroid shift, and cosine spectral similarity.
   - 对比两段 WAV 音频的七频段能量差值、质心偏移与余弦相似度。

## CLI Usage / 命令行用法

```bash
python -m src.wav_spectrum_peek --list-tools
python -m src.wav_spectrum_peek --tool analyze_wav_spectrum --args '{"input_path": "tone.wav", "fft_size": 1024}'
python -m src.wav_spectrum_peek --tool render_ascii_spectrum --args '{"input_path": "tone.wav"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
