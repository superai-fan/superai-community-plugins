# Bilingual Wordplay, Palindrome & Rhymes / 双语回文变位词与文字谜题工坊

Pure Python 3.12 standard-library MCP plugin (`superai-anagram-word-lab`) for English and Chinese wordplay analysis: palindrome verification with near-miss repair, anagram/letter-bank matching, pangram/lipogram/isogram checks, and deterministic puzzle generation.

纯 Python 3.12 标准库实现的中英文文字游戏与谜题工坊 MCP 插件，支持回文（字符/词级）检测与近似修复、变位词与字母池匹配、全字母句/禁字母句/异构词检验及可复现谜题生成。

## Tools / 工具列表

- `check_palindrome`: Check EN/ZH character-level, word-level, or strict palindromes, reporting mismatch pairs and whether removing one character yields a palindrome.
- `find_anagrams`: Compare two phrases for exact anagram equivalence, group candidate words into anagram families, or find sub-anagrams buildable from a letter bank.
- `check_word_constraints`: Verify pangram (A–Z coverage & perfect pangram), lipogram (forbidden letters), isogram (no repeats), abecedarian order, and simple rhyme-suffix groupings.
- `generate_word_puzzle`: Produce deterministic seeded anagram scrambles, letter-wheel puzzles, and hint cards from custom word lists or the built-in clean vocabulary.

## CLI Usage / 命令行用法

```bash
python -m src.anagram_word_lab --list-tools
python -m src.anagram_word_lab --tool check_palindrome --args '{"text": "上海自来水来自海上"}'
python -m src.anagram_word_lab --tool find_anagrams --args '{"source": "listen", "candidates": ["silent", "enlist", "tinsel", "hello"]}'
python -m src.anagram_word_lab --tool check_word_constraints --args '{"text": "The quick brown fox jumps over the lazy dog"}'
python -m src.anagram_word_lab --tool generate_word_puzzle --args '{"count": 4, "seed": 42}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
