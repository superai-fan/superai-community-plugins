# Audio LUFS & Dynamic Range QA Estimator / 音频响度与动态范围质检估算器

`superai-podcast-loudness-qa` runs offline K-weighted loudness proxy (LUFS), true-peak headroom, dynamic range, stereo phase correlation, and silence-gap QA checks on PCM WAV files using pure Python stdlib (`wave`, `struct`, `math`).

`superai-podcast-loudness-qa` 仅依赖 Python 标准库（`wave`、`struct`、`math`），对 PCM WAV 文件离线执行 K 加权 LUFS 响度估算、真峰值余量、动态范围、立体声相位相关性与静音段质检。

## Tools / 工具列表

1. **`audit_wav_loudness`**: Compute K-weighted integrated/short-term/momentary LUFS proxy, LRA proxy, crest factor, oversampled peak headroom, and pass/fail checks against target LUFS (`-16`, `-14`, `-23`, etc.).
   - 计算 K 加权综合/短时/瞬时 LUFS 估算值、动态范围、波峰因数与峰值余量，并对照目标响度输出质检结论。
2. **`recommend_gain_adjustment`**: Compute safe linear/dB gain adjustment and limiter headroom warning to hit a target loudness preset (`podcast_stereo`, `streaming`, `broadcast_ebu`).
   - 计算达成目标响度预设所需的安全增益调整量与限幅预警。
3. **`detect_silence_gaps`**: Locate leading/trailing and internal silence spans exceeding a duration threshold at a given dBFS gate.
   - 检测超过阈值时长的片头/片尾与中间静音段。
4. **`check_stereo_phase`**: Measure stereo L/R balance (dB), mid/side ratio, and Pearson phase correlation coefficient (`-1.0` to `+1.0`).
   - 测量左右声道平衡、Mid/Side 比例与相位相关系数，识别反相风险。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_loudness_qa --list-tools
python -m src.podcast_loudness_qa --tool audit_wav_loudness --args '{"input_path": "episode.wav", "target_lufs": -16.0}'
python -m src.podcast_loudness_qa --tool detect_silence_gaps --args '{"input_path": "episode.wav", "threshold_dbfs": -45.0, "min_gap_ms": 500}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
