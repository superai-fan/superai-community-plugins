# Pure-Python WAV Loudness Envelope & CSV (`wav-rms-timeline`)

纯 Python WAV 分段响度包络与 CSV 导出 — 100% pure Python 3.12 stdlib using `wave`, `struct`, `math`, and `csv`.

## Features / 功能特性

- **Windowed Loudness Envelope (`compute_rms_timeline`)**: Computes RMS dBFS, peak dBFS, crest factor, and clipped sample counts across fixed millisecond windows for 8/16/24-bit PCM WAV files.
- **CSV Timeline Export (`export_envelope_csv`)**: Formats window-by-window loudness metrics as clean RFC 4180 CSV text (and optionally writes to a caller-specified file).
- **Anomaly Detection (`find_level_anomalies`)**: Flags clipping bursts (near 0 dBFS) and quiet audio dropouts (below configurable threshold) with exact start/end times.
- **Standalone SVG Waveform Bars (`render_waveform_svg`)**: Renders crisp light/dark zero-CDN SVG peak/RMS bar charts highlighting flagged anomalies.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `compute_rms_timeline` | Compute windowed RMS/peak dBFS loudness envelope for a WAV file / 计算 WAV 分窗 RMS/峰值 dBFS 响度包络 |
| `export_envelope_csv` | Export windowed loudness envelope metrics as CSV / 将分段响度包络导出为 CSV 文本或文件 |
| `find_level_anomalies` | Detect clipping bursts and quiet dropouts across windows / 检测削波 burst 与低电平掉音区间 |
| `render_waveform_svg` | Render standalone zero-CDN SVG peak/RMS waveform bars / 渲染零外部依赖的纯 SVG 峰值/有效值波形条 |

## CLI Usage / 命令行用法

```bash
python -m src.wav_rms_timeline --list-tools
python -m src.wav_rms_timeline --tool compute_rms_timeline --args '{"input_path":"sample.wav","window_ms":100}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
