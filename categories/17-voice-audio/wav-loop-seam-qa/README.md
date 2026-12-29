# Seamless Audio Loop Point & Click Auditor / 音频无缝循环切点与爆音质检器

`superai-wav-loop-seam-qa` inspects PCM WAV loop seams for amplitude steps, slope/phase discontinuities, and click risks, searches optimal zero-crossing loop points, and renders click-free crossfaded loops using pure Python stdlib (`wave`, `struct`, `math`).

`superai-wav-loop-seam-qa` 仅依赖 Python 标准库（`wave`、`struct`、`math`），检测 WAV 循环接缝的幅值跳变与相位不连续风险，搜索最佳过零点循环边界并输出无缝交叉淡化循环音频。

## Tools / 工具列表

1. **`audit_loop_seam`**: Evaluate amplitude jump, derivative (slope) mismatch, RMS energy mismatch, and click severity across a specified `(loop_start_ms, loop_end_ms)` seam.
   - 评估指定循环边界处的幅值跳变、斜率差异、能量差与爆音风险等级。
2. **`find_best_loop_points`**: Search near target start/end times for zero-crossing, phase-matched sample pairs minimizing boundary discontinuity.
   - 在目标起止区间附近搜索最小化跳变与相位差的过零点切点。
3. **`render_seamless_loop`**: Apply an equal-power loop-tail crossfade into the loop head and save a click-free loopable WAV file (or multi-repeat preview).
   - 对循环尾部与头部应用等功率交叉淡化，生成可无缝循环播放的 WAV 文件。
4. **`measure_seam_clicks`**: Measure peak transient spikes (`delta_amp`) around loop edges and compare against internal waveform statistics.
   - 统计接缝处瞬态尖峰并与内部波形变化率对比。

## CLI Usage / 命令行用法

```bash
python -m src.wav_loop_seam_qa --list-tools
python -m src.wav_loop_seam_qa --tool audit_loop_seam --args '{"input_path": "bed.wav"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
