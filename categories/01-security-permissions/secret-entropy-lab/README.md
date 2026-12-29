# Credential Leak Entropy & FP Tuner / 凭据熵值与误报调优实验室

Offline credential-leak detection rule tuner built with pure Python 3.12 standard library. Scores candidate strings via Shannon entropy, character-class diversity, placeholder heuristics, and contextual allowlists. Zero network calls.

基于纯 Python 3.12 标准库的离线凭据泄露规则误报调优工具，提供香农熵评分、字符集分布画像、占位符启发式判断与上下文白名单评估，零网络调用。

## Features / 核心功能

- **Shannon Entropy Profiling**: Compute bits-per-char entropy, normalized entropy, character-class counts, and repetition ratio for candidate values.
- **Placeholder Detection**: Identify dummy/example markers, sequential runs, repeated characters, and known test-fixture contexts.
- **Contextual Scoring**: Combine entropy, prefix-shape hints, file path context, and allowlist patterns into a calibrated likelihood verdict.
- **Threshold Calibration**: Sweep entropy thresholds against labeled samples to report precision, recall, F1, and recommended cutoff.
- **Allowlist Evaluator**: Test candidate findings against regex/path/fingerprint allowlists without storing raw values.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `analyze_entropy` | Compute Shannon entropy and character-class profile / 计算香农熵与字符集分布 |
| `score_candidate` | Score a candidate hit with context and placeholder checks / 结合上下文评估误报概率 |
| `calibrate_threshold` | Sweep entropy thresholds for optimal precision/recall/F1 / 扫描最优熵值阈值 |
| `evaluate_allowlist` | Evaluate findings against path, regex, and hash allowlists / 评估白名单抑制效果 |
| `explain_prefix_shapes` | Inspect non-literal prefix-shape metadata for tuning / 查看前缀形态规则说明 |

## CLI Usage / 命令行用法

```bash
python -m src.secret_entropy_lab --list-tools
python -m src.secret_entropy_lab --tool analyze_entropy --args '{"value":"9fA2kL7mQ4xR8vP1zW6c"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("analyze_entropy", {"value": "9fA2kL7mQ4xR8vP1zW6c"})
print(res["ok"], res["result"]["shannon_entropy"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
