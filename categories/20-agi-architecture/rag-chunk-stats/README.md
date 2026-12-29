# Corpus Chunk Length & Vocabulary Profiler (`superai-rag-chunk-stats`)

**English** | Pure Python 3.12 stdlib MCP plugin that profiles pre-chunked RAG corpora with token/char percentiles, histograms, outlier detection, type-token vocabulary richness (TTR), CJK/Latin language mix, and empty/noise-chunk audits.

**中文** | 纯 Python 3.12 标准库 MCP 插件，剖析 RAG 语料切片长度分位数、直方图、异常切片、词汇丰富度（TTR）、中英文占比以及空白/低信息噪声切片。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `profile_chunk_lengths` | Compute p50/p90/p99 token/char lengths and histogram / 统计切片 Token/字符分位数与直方图 |
| `profile_vocabulary` | Measure vocab size, type-token ratio, and top terms / 统计词表规模、TTR 多样性与高频词 |
| `detect_language_mix` | Estimate CJK, Latin, digit, and symbol ratios per corpus / 估算语料中英文、数字与符号占比 |
| `find_noise_chunks` | Flag empty, punctuation-heavy, or repetitive noise chunks / 识别空白、标点过多或高度重复的噪声切片 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_chunk_stats --list-tools
python -m src.rag_chunk_stats --tool profile_chunk_lengths --args '{"chunks":[{"id":"c1","text":"RAG corpus chunk text sample."}]}'
```
