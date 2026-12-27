# Note Event Quantizer & Groove Swing Lab / 音符事件量化与律动摇摆工坊

`superai-midi-scale-quant` quantizes JSON MIDI-style note events (`pitch`, `start_beat`, `duration_beat`, `velocity`) to straight and triplet grids with swing %, deterministic humanize jitter, musical scale snapping, and polyphony cleanup using pure Python stdlib.

`superai-midi-scale-quant` 基于纯 Python 标准库对 JSON 音符事件轨道执行网格量化（1/4、1/8、1/16、1/32 与三连音）、摇摆律动（Swing）、确定性人性化微调、音阶吸附与同音复音重叠清理。

## Tools / 工具列表

1. **`quantize_note_events`**: Snap note start times toward straight or triplet grids with configurable strength %, swing %, and seeded timing/velocity humanization.
   - 将音符起始拍吸附至直拍或三连音网格，支持量化强度、Swing 摇摆与确定性人性化抖动。
2. **`snap_notes_to_scale`**: Snap out-of-key note pitches to the nearest pitch inside a target root + musical scale (`major`, `minor`, `dorian`, `pentatonic_minor`, `blues`, etc.).
   - 将离调音符吸附至指定根音与音阶内的最近合法音高。
3. **`cleanup_polyphony`**: Deduplicate identical overlapping notes, clamp stuck legato overlaps on the same pitch/channel, and enforce minimum note durations.
   - 移除重复同音、截断粘连重叠并保证最短音符时值。
4. **`analyze_groove_stats`**: Measure off-grid timing error (ms/beats), velocity dynamics, note density, pitch range, and out-of-scale note count.
   - 分析偏拍误差、力度动态范围、音符密度、音域与离调音数量。

## CLI Usage / 命令行用法

```bash
python -m src.midi_scale_quant --list-tools
python -m src.midi_scale_quant --tool quantize_note_events --args '{"notes": [{"pitch": 60, "start_beat": 0.03, "duration_beat": 0.5, "velocity": 96}, {"pitch": 64, "start_beat": 0.48, "duration_beat": 0.5, "velocity": 88}], "grid": "1/8", "swing_pct": 58}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
