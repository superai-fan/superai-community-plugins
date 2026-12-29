# Trie & Multi-Pattern Matcher / Trie 前缀树与多模式匹配器

Pure-Python 3.12 stdlib Trie prefix-index, weighted autocomplete, and single-pass Aho-Corasick multi-pattern matcher with span masking/highlighting and zero network calls.
纯 Python 3.12 标准库 Trie 前缀树、加权自动补全与单遍 Aho-Corasick 多模式匹配插件，支持精准区间掩码与高亮，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Weighted Prefix Autocomplete**: Builds a compact Trie from term-weight entries and returns ranked top-K prefix completions.
  **加权前缀补全**：按权重排序输出 Top-K 前缀候选。
- **Aho-Corasick Multi-Pattern Scan**: Scans arbitrary text in a single pass with failure links to locate every overlapping or longest-only match with exact `[start, end)` spans.
  **单遍多模式扫描**：支持重叠匹配或最长非重叠匹配，返回精准字符偏移。
- **Safe Masking & Highlighting**: Replaces matched spans with custom mask characters, redaction tags, or wrap delimiters without regex ReDoS risk.
  **安全掩码与高亮**：无正则回溯风险地批量掩码或高亮命中关键词。
- **Prefix Stats & LCP**: Computes longest common prefix, node compression stats, and prefix bucket counts.
  **前缀统计与公共前缀**：分析词典前缀分布与树节点规模。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `prefix_suggest` | Return weighted top-K prefix autocomplete suggestions using a Trie. |
| `scan_patterns` | Run single-pass Aho-Corasick multi-pattern matching with exact spans. |
| `mask_or_highlight` | Safely mask or highlight matched keywords in text without regex backtracking. |
| `trie_stats` | Compute longest common prefix, depth, node count, and shared-prefix metrics. |
| `longest_prefix_match` | Find the longest dictionary term matching the start of each input string. |

## CLI Usage / 命令行用法

```bash
python -m src.trie_prefix_kit --list-tools
python -m src.trie_prefix_kit --tool scan_patterns --args '{"text": "alpha beta gamma", "patterns": ["alpha", "gam"]}'
```

## Python API Example / Python 调用示例

```python
from src.trie_prefix_kit import handle_tool

out = handle_tool("prefix_suggest", {"terms": [{"term": "deploy", "weight": 10}, {"term": "debug", "weight": 5}], "prefix": "de"})
print(out["ok"], out["result"]["suggestions"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
