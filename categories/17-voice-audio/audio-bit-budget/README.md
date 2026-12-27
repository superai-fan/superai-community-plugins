# Audio File-Size, Bitrate & Hosting Budget (`audio-bit-budget`)

音频码率体积与播客托管带宽预算器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Exact File-Size Estimator (`estimate_audio_size`)**: Computes exact uncompressed PCM WAV size (44-byte RIFF header + PCM payload) and CBR/estimated sizes for `mp3`, `aac`, `opus`, and `flac` with ID3/container overhead.
- **Codec Comparison Table (`compare_codec_profiles`)**: Side-by-side size, compression ratio, and recommended use-case table comparing mono/stereo voice and music bitrates.
- **Max Runtime Ceiling (`solve_max_duration`)**: Solves the maximum episode duration (seconds and `HH:MM:SS`) that fits inside a given file-size limit (e.g., 25 MB, 100 MB, 200 MB).
- **Podcast Hosting & Egress Budget (`estimate_hosting_budget`)**: Projects monthly/annual archive storage GB, download egress GB, and optional cost from episode frequency, average duration, bitrate, and monthly downloads.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `estimate_audio_size` | Calculate PCM WAV or compressed MP3/AAC/Opus/FLAC byte estimates / 估算 WAV 无损或有损编码音频文件体积 |
| `compare_codec_profiles` | Compare multiple codec/bitrate options for a given episode duration / 对比多种编码与码率在目标时长下的体积与压缩比 |
| `solve_max_duration` | Compute maximum audio duration fitting within a file-size cap / 反向求解文件体积上限对应的最长音频时长 |
| `estimate_hosting_budget` | Project monthly/annual podcast storage and download egress budgets / 测算播客托管的月/年存储空间与下行流量成本 |

## CLI Usage / 命令行用法

```bash
python -m src.audio_bit_budget --list-tools
python -m src.audio_bit_budget --tool estimate_audio_size --args '{"duration_sec":3600,"codec":"mp3","bitrate_kbps":128}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
