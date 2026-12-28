# Statistical Text Profiler / 文本统计与可读性分析器

Pure-Python 3.12 stdlib statistical text analyzer computing n-grams, entropy, Zipf slope, readability indices, lexical diversity, and token burstiness with zero external dependencies and zero network calls.
纯 Python 3.12 标准库文本统计分析插件，支持 N-gram 分布、信息熵、齐普夫斜率、多种可读性指数、词汇多样性与突发性计算。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **N-gram & Markov Transitions**: Extracts top word/character n-grams, conditional transition probabilities `P(next|prev)`, and Shannon entropy rates.
  **N-gram 与马尔可夫转移**：统计高频片段与条件转移概率。
- **Zipf Law Slope**: Fits log-log rank-frequency regression to estimate Zipf exponent and `R²` goodness of fit.
  **齐普夫斜率拟合**：评估文本词频是否符合自然语言幂律分布。
- **Readability Scores**: Calculates Flesch Reading Ease, Flesch-Kincaid Grade, Automated Readability Index (ARI), and Coleman-Liau Index.
  **多维度可读性指数**：提供四种经典英文可读性指标与年级映射。
- **Lexical Diversity & Burstiness**: Computes Type-Token Ratio (TTR), root TTR, hapax legomena ratio, MTLD-lite factor, and inter-arrival burstiness per term.
  **词汇多样性与突发性**：衡量用词丰富度与关键术语的聚集程度。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `ngram_profile` | Compute top word/char n-grams, entropy, and Markov transition probabilities. |
| `zipf_analysis` | Estimate log-log Zipf power-law exponent, R², and top ranked terms. |
| `readability_scores` | Compute Flesch Reading Ease, Flesch-Kincaid Grade, ARI, and Coleman-Liau scores. |
| `lexical_diversity` | Compute TTR, root TTR, hapax ratio, and MTLD-lite diversity metrics. |
| `term_burstiness` | Compute inter-arrival burstiness `B = (σ - μ) / (σ + μ)` for repeated terms. |

## CLI Usage / 命令行用法

```bash
python -m src.markov_text_stats --list-tools
python -m src.markov_text_stats --tool readability_scores --args '{"text": "Short clear sentences are easy to read. Keep explanations simple."}'
```

## Python API Example / Python 调用示例

```python
from src.markov_text_stats import handle_tool

out = handle_tool("ngram_profile", {"text": "to be or not to be", "n": 2})
print(out["ok"], out["result"]["top_ngrams"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
