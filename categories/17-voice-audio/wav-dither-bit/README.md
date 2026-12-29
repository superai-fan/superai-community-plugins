# Pure-Python WAV Bit-Depth & TPDF Dither / 纯 Python WAV 位深转换与 TPDF 抖动器

`superai-wav-dither-bit` converts uncompressed PCM WAV files between 8-bit, 16-bit, and 24-bit depths with deterministic TPDF/RPDF dithering and measures quantization noise-floor SNR using pure Python stdlib (`wave`, `struct`, `math`, `random`).

`superai-wav-dither-bit` 仅依赖 Python 标准库（`wave`、`struct`、`math`、`random`），实现 8/16/24-bit PCM WAV 位深转换、确定性 TPDF/RPDF 抖动以及量化噪声信噪比（SNR）测量。

## Tools / 工具列表

1. **`convert_wav_bit_depth`**: Quantize a PCM WAV to 8, 16, or 24 bits with optional `tpdf`, `rpdf`, or `none` dithering and peak safety headroom.
   - 将 WAV 量化转换至 8/16/24-bit，支持 `tpdf`、`rpdf` 或 `none` 抖动模式与峰值余量保护。
2. **`measure_quantization_snr`**: Compute theoretical and empirical SNR/error floor dBFS when quantizing an input WAV to a target bit depth.
   - 测量目标位深量化时的理论与实测信噪比（SNR）及量化误差底噪。
3. **`compare_dither_modes`**: Compare `none`, `rpdf`, and `tpdf` quantization error RMS, peak error, and zero-error ratio side by side.
   - 横向对比无抖动、矩形抖动与三角抖动的误差 RMS 与峰值指标。
4. **`analyze_wav_bit_stats`**: Inspect current WAV bit depth, dynamic headroom, theoretical SNR ceiling, and unused LSB padding hints.
   - 检查 WAV 当前位深、峰值余量与理论动态范围。

## CLI Usage / 命令行用法

```bash
python -m src.wav_dither_bit --list-tools
python -m src.wav_dither_bit --tool measure_quantization_snr --args '{"input_path": "master.wav", "target_bits": 16}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
