# Broadcast Delivery Audio Spec Validator (`podcast-audio-spec`)

播客与广播音频交付规格校验器 — 100% pure Python 3.12 stdlib using `wave`, `struct`, and `math`.

## Features / 功能特性

- **WAV Technical Inspector (`inspect_wav_header_and_stats`)**: Reads WAV header metadata and computes peak dBFS, RMS dBFS, crest factor, clipped sample count, DC offset, and leading/trailing silence durations.
- **Delivery Profile Validation (`validate_delivery_profile`)**: Validates a WAV file against `apple_podcasts`, `spotify_podcast`, `ebu_broadcast`, or `custom` overrides and returns pass/fail checks with remediation advice.
- **Multi-Profile Comparison (`compare_wav_against_profiles`)**: Runs one audio master against all built-in delivery profiles simultaneously to flag platform compatibility gaps.
- **Profile Catalog (`list_delivery_profiles`)**: Exposes structured specification thresholds for all built-in podcast and broadcast delivery profiles.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_delivery_profile` | Validate a WAV file against Apple, Spotify, or EBU delivery specs / 按指定平台规范校验 WAV 音频交付规格 |
| `inspect_wav_header_and_stats` | Inspect WAV format, dBFS stats, clipping, DC offset, and head/tail silence / 检测 WAV 头信息、电平、削波、直流偏置与首尾静音 |
| `compare_wav_against_profiles` | Compare a WAV file against all built-in delivery profiles at once / 一键对比 WAV 与全部内置播客/广播交付规范 |
| `list_delivery_profiles` | List supported podcast and broadcast delivery spec profiles / 获取内置平台音频交付规格表 |

## CLI Usage / 命令行用法

```bash
python -m src.podcast_audio_spec --list-tools
python -m src.podcast_audio_spec --tool list_delivery_profiles --args '{}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
