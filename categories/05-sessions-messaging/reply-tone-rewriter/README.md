# Reply Tone Rewriter / 回复语气分析与润色器

Pure-Python 3.12 stdlib offline message tone analyzer, phrase-swap rewriter, and drafting rubric evaluator.
纯 Python 3.12 标准库离线回复语气分析、短语替换润色与写作规范检查插件。

- Homepage: <https://superai.fan/plugins/reply-tone-rewriter>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **6-Dimension Tone Scoring**: Evaluates clarity, politeness, assertiveness, conciseness, actionability, and readability (with passive-voice and jargon ratios).
  **六维语气评分**：评估清晰度、礼貌度、坚定度、简洁度、可执行性与可读性。
- **Targeted Phrase Swaps**: Suggests concrete EN/ZH replacements tailored to `concise`, `diplomatic`, `executive`, or `friendly` targets.
  **目标语气短语替换**：按简洁、委婉、高管、友好四种风格给出短语优化建议。
- **Deterministic Rewrite & Comparison**: Applies non-overlapping swaps and reports before/after tone score deltas across all four variants.
  **确定性改写与对比**：应用替换并对比四种语气版本的得分变化。
- **Drafting Rubric Gate**: Checks configurable rules for max word count, passive-voice ceiling, required next step, jargon bans, and minimum scores.
  **写作规范校验**：按可配置阈值输出通过/不通过门禁与改进清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_message_tone` | Score a draft message across tone, readability, jargon, and passive voice. |
| `suggest_phrase_swaps` | Return targeted phrase swap suggestions for a chosen tone. |
| `rewrite_message_draft` | Rewrite a draft using phrase swaps and compute before/after score deltas. |
| `compare_tone_variants` | Compare all four target tones side-by-side. |
| `check_drafting_rubric` | Validate a message draft against configurable rubric gates. |

## CLI Usage / 命令行用法

```bash
python -m src.reply_tone_rewriter --list-tools
python -m src.reply_tone_rewriter --tool rewrite_message_draft --args '{"text": "In order to leverage synergy, please send the report ASAP.", "target_tone": "concise"}'
```

## Python API Example / Python 调用示例

```python
from src.reply_tone_rewriter import handle_tool

out = handle_tool(
    "analyze_message_tone",
    {"text": "Thanks for sharing! I will review the spec by Friday and share next steps."},
)
print(out["ok"], out["result"]["scores"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
