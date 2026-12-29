# Multi-Speaker Audio Drama Script Compiler / 多人有声剧台本与角色分工编译器

`superai-voice-cast-script` parses Fountain and Markdown multi-speaker audio drama scripts (scenes, SFX cues, parentheticals, and dialogue), validates cast rosters, computes character stats, and compiles actor-specific cue sheets using pure Python stdlib.

`superai-voice-cast-script` 解析 Fountain 与 Markdown 格式的多人有声剧台本（场次、音效提示、括号表演指示与对白），校验演员角色表，统计角色台词与时长，并生成演员专属录制提示单。

## Tools / 工具列表

1. **`parse_drama_script`**: Extract scenes, SFX cues, dialogue entries, parenthetical directions, and total estimated runtime.
   - 解析场次、音效提示、对白条目、括号表演指示与总预计时长。
2. **`validate_cast_roster`**: Check parsed script roles against a cast dictionary to flag missing actor assignments, unlisted speaking characters, and unused cast entries.
   - 核对台本角色与演员名单，标记未分配角色、未登记说话人与闲置演员。
3. **`compute_character_stats`**: Summarize per-character line counts, word/CJK counts, talk-share percentage, scene appearances, and estimated studio runtime.
   - 统计每个角色的台词句数、词数/字数、占比、出场场次与预计时长。
4. **`build_actor_cue_sheet`**: Generate a focused Markdown cue sheet for a single character including preceding cue-in lines and SFX context.
   - 为指定角色生成精简 Markdown 录制提示单，包含上一句接词与音效提示。

## CLI Usage / 命令行用法

```bash
python -m src.voice_cast_script --list-tools
python -m src.voice_cast_script --tool compute_character_stats --args '{"script": "INT. STUDIO - DAY\n[SFX: Chime]\nALICE: (warmly) Welcome back!\nBOB: Glad to be here."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
