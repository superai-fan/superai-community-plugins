# Haiku, Tanka & Poetic Rhythm Analyzer (`haiku-meter-craft`)

**俳句短歌与格律节奏分析工坊** — Zero-dependency pure Python 3.12 MCP plugin for English syllable & CJK/kana mora counting, poetic form validation (Haiku, Tanka, Limerick, Couplet, Quatrain), phonetic rhyme hints, and seasonal kigo motif detection.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `count_syllables` | Estimate English syllables and CJK/kana mora counts per word and line. | 逐词逐行估算英文音节数与中日文汉字/假名拍数。 |
| `check_poem_form` | Validate poem meter against `haiku`, `tanka`, `limerick`, `couplet`, or `quatrain`. | 按俳句、短歌、打油诗、对句或四行诗校验格律与音节差值。 |
| `analyze_rhyme_and_kigo` | Detect end-rhyme groupings (AABB/ABAB/AABBA) and bilingual seasonal kigo imagery. | 识别尾韵分组与中英文四季季语意象。 |
| `suggest_meter_revisions` | Emit targeted line-by-line trim/expand guidance to hit a target meter pattern. | 针对偏长或偏短的诗行给出精确增减音节建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.haiku_meter_craft --list-tools
python -m src.haiku_meter_craft --tool check_poem_form --args '{"form": "haiku", "poem": "An old silent pond\nA frog jumps into the pond\nSplash silence again"}'
python -m src.haiku_meter_craft --tool analyze_rhyme_and_kigo --args '{"poem": "Bright snow on the pine\nQuiet lantern starts to shine"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
