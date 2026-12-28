# Two-Point Subtitle Drift Linear Calib (`srt-shift-stretch`)

双锚点字幕偏移与帧率漂移线性校准器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **Two-Point Affine Calibration (`calibrate_by_two_points`)**: Solves exact `t' = a*t + b` from early and late reference anchors `(src_1, target_1)` and `(src_2, target_2)` and transforms every cue in SRT or WebVTT.
- **Framerate Conversion (`convert_subtitle_framerate`)**: Converts subtitle timing cleanly between `23.976`, `24`, `25`, `29.97`, and `30` fps (e.g., PAL speedup or NTSC pulldown drift) with optional constant offset.
- **Affine Model Solver (`solve_affine_transform`)**: Computes scale factor `a`, offset `b`, total drift over a given runtime, and closest standard fps ratio match.
- **Constant Offset Shift (`shift_subtitle_offset`)**: Applies a uniform millisecond shift with safe non-negative clamping.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `calibrate_by_two_points` | Solve `t' = a*t + b` from two anchors and recalibrate SRT/VTT / 由双锚点求解仿射参数并重排整份字幕 |
| `convert_subtitle_framerate` | Convert SRT/VTT timestamps between PAL/NTSC framerates / 在 23.976/24/25/29.97/30 fps 间转换字幕时间轴 |
| `solve_affine_transform` | Compute affine slope/offset and match closest fps ratio / 求解线性偏移斜率并匹配最接近的帧率比例 |
| `shift_subtitle_offset` | Shift all subtitle cues by a constant millisecond offset / 对整份字幕施加固定毫秒偏移 |

## CLI Usage / 命令行用法

```bash
python -m src.srt_shift_stretch --list-tools
python -m src.srt_shift_stretch --tool solve_affine_transform --args '{"src_t1":"00:00:10,000","dst_t1":"00:00:11,000","src_t2":"01:00:10,000","dst_t2":"01:00:14,600"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
