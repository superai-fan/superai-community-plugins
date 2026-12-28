# Edit Script & Sequence Alignment / 编辑脚本与序列对齐工具

Pure-Python 3.12 stdlib edit-script, LCS alignment, word-level diff, and similarity matrix toolkit with zero third-party packages and zero network calls.
纯 Python 3.12 标准库编辑脚本、LCS 最长公共子序列、词级差异与成对相似度矩阵工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Full Edit Scripts & Replay**: Computes Wagner-Fischer (Levenshtein) or Damerau-Levenshtein (with adjacent swaps) minimal edit operations (`equal`, `insert`, `delete`, `replace`, `swap`) and replays scripts deterministically to transform source into target.
  **编辑脚本与回放**：生成完整操作序列并支持精确重放还原目标文本。
- **LCS Sequence Alignment**: Finds Longest Common Subsequence strings, coverage ratios, and inline change markup.
  **LCS 序列对齐**：输出最长公共子序列、覆盖率与内联标记。
- **Word-Level Diffing**: Compares prose token-by-token preserving whitespace and punctuation with side-by-side markup and change counts.
  **词级对比**：按词粒度标注增删改并生成摘要统计。
- **Pairwise Similarity Matrix**: Builds distance and normalized similarity matrices across string collections highlighting closest and farthest pairs.
  **成对相似度矩阵**：批量对比多条文本并定位最相似/最差异组合。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `edit_script` | Compute minimal insert/delete/replace/swap edit operations between two strings. |
| `apply_edit_script` | Replay a generated edit script onto source text with strict verification. |
| `lcs_alignment` | Compute Longest Common Subsequence and coverage stats between two strings. |
| `word_level_diff` | Compute token-aware word-level diff with inline markup and stats. |
| `similarity_matrix` | Compute pairwise normalized similarity and distance matrix for a list of strings. |

## CLI Usage / 命令行用法

```bash
python -m src.levenshtein_diff_op --list-tools
python -m src.levenshtein_diff_op --tool edit_script --args '{"source": "kitten", "target": "sitting"}'
```

## Python API Example / Python 调用示例

```python
from src.levenshtein_diff_op import handle_tool

out = handle_tool("word_level_diff", {"source": "fast red fox", "target": "quick red dog"})
print(out["ok"], out["result"]["inline_markup"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
