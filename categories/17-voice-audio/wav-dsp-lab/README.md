# Pure-Python WAV DSP & Tone Lab / 纯 Python WAV 音频处理与合成实验室

`superai-wav-dsp-lab` is a zero-dependency pure-Python (`wave`, `struct`, `math`) audio DSP and synthesis plugin.

`superai-wav-dsp-lab` 是一个仅依赖 Python 标准库（`wave`、`struct`、`math`）的 WAV 音频处理与合成插件，零第三方依赖，支持本地安全离线运行。

## Tools / 工具列表

1. **`synthesize_tone`**: Generate multi-note chimes, sine/square/triangle/sawtooth tones, or sweeps with ADSR-style fade envelopes and save to a 16-bit PCM WAV file.
   - 生成多音符提示音、正弦/方波/三角波/锯齿波或扫频信号，支持淡入淡出包络并输出 16-bit PCM WAV 文件。
2. **`process_wav`**: Apply a DSP chain (mono downmix, DC-offset removal, windowed-sinc FIR low-pass/high-pass filter, peak or RMS gain normalization, fade-in/out) to an input WAV file and write the processed WAV.
   - 对输入 WAV 执行处理链：单声道混缩、直流偏置消除、窗函数 FIR 低通/高通滤波、峰值或 RMS 归一化、淡入淡出。
3. **`analyze_wav`**: Measure sample rate, channels, duration, peak/RMS dBFS, crest factor, DC offset, clipped sample count/ratio, and silence ratio.
   - 测量采样率、声道数、时长、峰值/RMS dBFS、波峰因数、直流偏置、削波采样数与比例以及静音占比。
4. **`design_fir_kernel`**: Compute Hamming-windowed sinc FIR low-pass or high-pass filter coefficients for custom DSP inspection.
   - 生成汉明窗 sinc FIR 低通或高通滤波器系数，便于检验频率响应与参数调试。

## CLI Usage / 命令行用法

```bash
python -m src.wav_dsp_lab --list-tools
python -m src.wav_dsp_lab --tool synthesize_tone --args '{"output_path": "chime.wav", "notes": [{"freq_hz": 523.25, "duration_ms": 180}, {"freq_hz": 659.25, "duration_ms": 220}]}'
python -m src.wav_dsp_lab --tool analyze_wav --args '{"input_path": "chime.wav"}'
python -m src.wav_dsp_lab --tool process_wav --args '{"input_path": "chime.wav", "output_path": "clean.wav", "mono": true, "remove_dc": true, "lowpass_hz": 3000, "target_peak_dbfs": -3.0}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
