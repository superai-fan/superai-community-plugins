# Pronunciation Lexicon & Phoneme Hint Manager / 专有名词发音词典与音标标注器

`superai-voice-glossary-ipa` validates TTS pronunciation lexicons (IPA phonemes, aliases, and respellings), detects homographs and acronyms in voiceover scripts, annotates text/SSML cleanly, and exports W3C PLS 1.0 XML lexicons using pure Python stdlib.

`superai-voice-glossary-ipa` 校验 TTS 发音词典（IPA 音标、别名与谐音提示），扫描口播稿中的英文多音同形词与大写缩写，安全生成文本/SSML 标注，并导出 W3C PLS 1.0 XML 词典。

## Tools / 工具列表

1. **`validate_lexicon`**: Validate lexicon entries for duplicate graphemes, missing `phoneme`/`alias`, suspicious non-IPA characters, and blank terms.
   - 校验词典重复词条、缺失音标或别名、异常字符及空项问题。
2. **`scan_script_pronunciation`**: Scan a script to detect ambiguous English homographs (`read`, `lead`, `tear`, `live`, `record`, etc.), uppercase acronyms lacking overrides, and matched lexicon terms.
   - 扫描脚本中的英文多音同形词、未配置读法的大写缩写以及已命中的词典项。
3. **`apply_lexicon_to_text`**: Apply lexicon rules to text outputting `alias` plain text, `ssml` (`<phoneme>` / `<sub>`), or `annotated` bracket hints.
   - 按 `alias`、`ssml` 或 `annotated` 模式将发音规则应用至脚本文本。
4. **`export_pls_xml`**: Export a validated pronunciation lexicon to W3C Pronunciation Lexicon Specification (PLS 1.0) XML.
   - 将词典导出为标准 W3C PLS 1.0 XML 文件。

## CLI Usage / 命令行用法

```bash
python -m src.voice_glossary_ipa --list-tools
python -m src.voice_glossary_ipa --tool scan_script_pronunciation --args '{"script": "Please read the API lead guide before the live demo."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
