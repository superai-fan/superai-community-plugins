# Quote Verify Card / 引用金句核验卡片

Pure Python 3.12 stdlib pull-quote and testimonial extractor/verifier. Locks quotes to exact transcript spans, validates ordered ellipsis segments, checks speaker attribution, and scores length fit for social/slide/testimonial cards.

纯 Python 3.12 标准库实现的引用金句提取与核验插件。锁定原文字符偏移、校验省略号顺序忠实度与说话人归因，并评估各类展示卡片的长度适配。

## Features / 功能特性

- **Pull-Quote Extraction / 金句自动提取**: Ranks quotable sentences by specificity, numeric proof, conciseness, and clean boundaries.
- **Exact & Ellipsis Span Verification / 原文区间与省略号核验**: Verifies exact matches, whitespace-normalized matches, ordered `...`/`…` spans, and misattribution errors.
- **Card Length Fit Scoring / 卡片长度评分**: Checks fit against `badge` (90), `slide` (160), `testimonial` (240), and `post` (280) presets.
- **Batch Auditing / 批量核验**: Summarizes verification rate, altered quotes, and speaker mismatches.
- **Card Rendering / 卡片渲染**: Generates verified Markdown blockquote cards or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_pull_quotes` | Rank quotable statements from a transcript / 从逐字稿提取候选金句 |
| `verify_quote_span` | Verify exact/ellipsis span fidelity and attribution / 核验原文区间、省略号与归因 |
| `score_quote_card_fit` | Score quote length fit for card presets / 评估卡片长度与排版适配 |
| `verify_quote_batch` | Batch-verify multiple quote cards / 批量核验引用卡片 |
| `render_quote_cards` | Output verified Markdown or JSON cards / 输出核验后的 Markdown 或 JSON 卡片 |

## CLI Usage / 命令行用法

```bash
python -m src.quote_verify_card --list-tools
python -m src.quote_verify_card --tool verify_quote_span --args '{"transcript":"Alice: We cut deploy time by 60% in one quarter.","quote":"We cut deploy time by 60%","speaker":"Alice"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "verify_quote_span",
    {
        "transcript": "Alice: Latency dropped from 400ms to 90ms after switching pools.",
        "quote": "Latency dropped ... after switching pools.",
        "speaker": "Alice",
    },
)
print(out["result"]["verified"], out["result"]["match_mode"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
