# SSML Prosody & Speech Script Builder / SSML 韵律与口播标注生成器

`superai-ssml-speech-craft` compiles readable voiceover scripts or structured speech segments into safe XML-escaped W3C SSML 1.0, estimates bilingual spoken duration, and validates existing SSML documents offline.

`superai-ssml-speech-craft` 将可读口播脚本或结构化语音片段编译为安全 XML 转义的 W3C SSML 1.0，支持中英文口播时长估算与离线 SSML 校验。

## Tools / 工具列表

1. **`build_ssml`**: Compile structured segments (`text`, `break`, `emphasis`, `prosody`, `say_as`, `phoneme`) into safe XML-escaped `<speak>` SSML with optional `<voice>` and `<prosody>` defaults.
   - 将结构化口播片段编译为 XML 安全转义的 `<speak>` SSML。
2. **`compile_script_to_ssml`**: Convert lightweight inline markup (`[pause:500ms]`, `*emphasis*`, `[say:digits]1234[/say]`, `[rate:slow]...[/rate]`) into SSML.
   - 将轻量口播标记（如 `[pause:500ms]`、`*emphasis*`、`[say:digits]...[/say]`、`[rate:slow]...[/rate]`）编译为 SSML。
3. **`estimate_ssml_duration`**: Estimate spoken duration (seconds, break share, words/CJK chars) factoring in `<break>` times and `<prosody rate="...">` multipliers.
   - 结合 `<break>` 停顿与 `<prosody rate>` 语速倍率估算中英文口播总时长。
4. **`validate_ssml`**: Validate SSML XML well-formedness, allowed tags/attributes, `<break time>` bounds, `<emphasis level>`, `<say-as interpret-as>`, and nested `<prosody>` warnings.
   - 校验 SSML XML 良构性、标签与属性白名单、停顿上限、重音与 `say-as` 属性合法性。

## CLI Usage / 命令行用法

```bash
python -m src.ssml_speech_craft --list-tools
python -m src.ssml_speech_craft --tool compile_script_to_ssml --args '{"script": "Welcome! [pause:400ms] Today is *launch day*.", "lang": "en-US"}'
python -m src.ssml_speech_craft --tool estimate_ssml_duration --args '{"ssml": "<speak>Hello world.<break time=\"500ms\"/>Let us begin.</speak>"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
