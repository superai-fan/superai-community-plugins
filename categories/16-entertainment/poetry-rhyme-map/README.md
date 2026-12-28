# End-Rhyme Scheme & Stanza Pattern Analyzer / 诗歌韵脚模式与节拍结构分析工坊

Pure Python 3.12 standard-library MCP plugin (`superai-poetry-rhyme-map`) for analyzing English poem end-rhyme schemes, syllable cadence, stanza symmetry, slant rhymes, and internal rhymes.

纯 Python 3.12 标准库实现的英文诗歌韵脚与节拍结构分析 MCP 插件，支持识别 ABAB、AABB、ABBA、五行打油诗（limerick）与十四行诗（sonnet）韵脚，统计音节与对称度，并分析近似韵和行内押韵。

## Tools / 工具列表

- `analyze_rhyme_scheme`: Map every line's final word to a phonetic-tail rhyme group (`A`, `B`, `C`, ...), split stanzas, and recognize classic poetic forms.
- `count_syllables_and_meter`: Estimate syllables per word and per line, compute mean/variance/symmetry score, and detect pentameter/tetrameter/haiku cadence hints.
- `compare_rhyme_pair`: Classify two words as `exact_rhyme`, `assonance`, `consonance`, or `none`, showing their extracted phonetic tails.
- `audit_stanza_structure`: Audit stanza balance, repeated refrains, internal rhymes, and rhyme-scheme consistency across stanzas.

## CLI Usage / 命令行用法

```bash
python -m src.poetry_rhyme_map --list-tools
python -m src.poetry_rhyme_map --tool analyze_rhyme_scheme --args '{"poem": "Roses are red\nViolets are blue\nSugar is sweet\nAnd so are you"}'
python -m src.poetry_rhyme_map --tool count_syllables_and_meter --args '{"poem": "An old silent pond\nA frog jumps into the pond\nSplash silence again"}'
python -m src.poetry_rhyme_map --tool compare_rhyme_pair --args '{"word_a": "night", "word_b": "bright"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
