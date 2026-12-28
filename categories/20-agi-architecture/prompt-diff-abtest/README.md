# Prompt Variant A/B Diff & Stat Analyzer / 提示词版本差异与 A/B 统计分析器

`superai-prompt-diff-abtest` is a pure-stdlib MCP plugin for structural prompt template diffing, statistical A/B significance testing, and sample-size planning.

本插件为纯 Python 3.12 标准库实现的提示词版本对比与 A/B 统计检验引擎，支持结构差异分析、配对 Bootstrap、McNemar、Welch t 检验及样本量估算。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_prompts` | Computes unified line diff, placeholder variable changes (`{{var}}`), instruction/constraint deltas, and token delta between baseline and variant prompts. | 对比基线与变体提示词的行级差异、模板变量增删、规则约束变化与 Token 增减。 |
| `analyze_ab_binary` | Compares paired pass/fail outcomes using McNemar continuity-corrected chi-square, exact sign-test p-value proxy, lift, and Wilson CIs. | 对配对通过/失败结果执行 McNemar 连续性校正检验、提升幅度与 Wilson 置信区间分析。 |
| `analyze_ab_scores` | Compares continuous scores across A/B variants via Welch's t-test (with normal-tail p-value) and deterministic paired bootstrap confidence intervals. | 对连续得分运行 Welch t 检验与确定性配对 Bootstrap 置信区间及效应量 Cohen's d。 |
| `estimate_sample_size` | Plans minimum cases per variant for desired baseline rate, minimum detectable effect (MDE), alpha, and statistical power. | 根据基线通过率、最小可检测效应（MDE）、显著性水平与检验功效估算所需最小样本量。 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_diff_abtest --list-tools
python -m src.prompt_diff_abtest --tool diff_prompts --args '{"prompt_a":"Hello {{name}}.","prompt_b":"Hello {{name}}. Be concise."}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
