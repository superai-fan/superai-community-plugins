# ASR Transcript WER, CER & Diff Evaluator (`transcript-qa-wer`)

语音转写词错率 WER/字错率 CER 评测器 — 100% pure Python 3.12 stdlib.

## Features / 功能特性

- **WER Computation (`compute_wer`)**: Exact Levenshtein token alignment returning Word Error Rate, substitutions, deletions, insertions, hits, and word accuracy.
- **CER Computation (`compute_cer`)**: Character-level error rate ideal for Chinese/Japanese/Korean and mixed EN+CJK transcripts with configurable space and punctuation stripping.
- **Aligned Diff Report (`aligned_transcript_diff`)**: Side-by-side operation log (`equal`, `substitute`, `delete`, `insert`) and inline Markdown diff visualization.
- **Batch Corpus Evaluation (`evaluate_asr_batch`)**: Computes micro-averaged and macro-averaged WER/CER across multiple utterances with worst-sample ranking.

## MCP Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `compute_wer` | Compute Word Error Rate and S/D/I breakdown / 计算词错率 WER 及替换/删除/插入明细 |
| `compute_cer` | Compute Character Error Rate for CJK/EN text / 计算中英文字符错误率 CER |
| `aligned_transcript_diff` | Generate token-aligned diff operations and inline markup / 生成逐词对齐差异列表与标注文本 |
| `evaluate_asr_batch` | Batch evaluate reference/hypothesis pairs with micro/macro averages / 批量评测转写对并输出微/宏平均指标 |

## CLI Usage / 命令行用法

```bash
python -m src.transcript_qa_wer --list-tools
python -m src.transcript_qa_wer --tool compute_wer --args '{"reference":"hello world","hypothesis":"hello word"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
