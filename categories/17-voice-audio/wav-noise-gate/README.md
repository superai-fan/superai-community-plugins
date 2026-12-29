# Pure-Python WAV Noise Gate & Compressor / 纯 Python WAV 噪声门与动态压缩器

`superai-wav-noise-gate` runs an envelope-follower noise gate and soft-knee dynamic range compressor over uncompressed PCM WAV files using pure Python stdlib (`wave`, `struct`, `math`).

`superai-wav-noise-gate` 仅依赖 Python 标准库（`wave`、`struct`、`math`），对 PCM WAV 文件执行包络跟随噪声门与软拐点动态压缩处理并输出增益衰减统计。

## Tools / 工具列表

1. **`apply_noise_gate`**: Attenuate low-level room hiss below `threshold_dbfs` with smooth `attack_ms`, `hold_ms`, `release_ms`, and `floor_db` range control.
   - 对低于阈值的环境底噪进行平滑衰减，支持启动/保持/释放时间与衰减深度控制。
2. **`apply_compressor`**: Apply a soft-knee dynamic range compressor (`threshold_dbfs`, `ratio`, `knee_db`, `makeup_db`) reporting average/max gain reduction.
   - 执行软拐点动态压缩与补偿增益，报告平均与最大增益衰减量。
3. **`process_voice_dynamics`**: Chain noise gate followed by soft-knee compressor and peak safety clamp in a single pass.
   - 一键串联噪声门、压缩器与峰值安全限幅处理人声。
4. **`measure_dynamics_profile`**: Measure peak dBFS, RMS dBFS, crest factor, quiet-floor percentile, and recommended gate threshold.
   - 测量峰值、RMS、波峰因数与底噪分位数并推荐噪声门阈值。

## CLI Usage / 命令行用法

```bash
python -m src.wav_noise_gate --list-tools
python -m src.wav_noise_gate --tool measure_dynamics_profile --args '{"input_path": "voice.wav"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
