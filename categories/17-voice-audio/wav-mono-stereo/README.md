# WAV Channel Balance, Phase & Mid-Side Lab / WAV 声道平衡相位与中侧分析实验室

`superai-wav-mono-stereo` analyzes stereo PCM WAV files for L/R balance, phase correlation, Mid/Side ratio, and stereo width, and provides safe mono fold-down, balance correction, and Mid/Side stem splitting using pure Python stdlib.

`superai-wav-mono-stereo` 仅依赖 Python 标准库（`wave`、`struct`、`math`），提供 WAV 左右声道平衡、相位相关性、中侧（Mid/Side）能量比分析以及安全单声道混缩、平衡校正与中侧分轨导出。

## Tools / 工具列表

1. **`analyze_stereo_field`**: Compute L/R RMS dBFS, balance offset (dB), Pearson phase correlation, Mid/Side ratio, stereo width index, and mono-compatibility status.
   - 计算左右声道 RMS 电平、平衡偏差、相位相关系数、中侧比、立体声宽度与单声道兼容性。
2. **`fold_to_mono_wav`**: Safely fold a stereo WAV to mono with cancellation detection and optional right-channel polarity flip before summing.
   - 将立体声 WAV 安全混缩为单声道，检测抵消风险并支持可选反相修复。
3. **`correct_lr_balance`**: Match left and right channel RMS levels to center stereo imaging (with optional L/R swap).
   - 自动校正左右声道电平平衡（支持可选声道互换）。
4. **`split_mid_side_wavs`**: Export separate mono Mid (`(L+R)/2`) and Side (`(L-R)/2`) WAV files for inspection or processing.
   - 导出独立的 Mid（中置）与 Side（侧边）单声道 WAV 分轨。

## CLI Usage / 命令行用法

```bash
python -m src.wav_mono_stereo --list-tools
python -m src.wav_mono_stereo --tool analyze_stereo_field --args '{"input_path": "mix.wav"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
