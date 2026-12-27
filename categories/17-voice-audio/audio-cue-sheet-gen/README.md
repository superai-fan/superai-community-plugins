# CUE Sheet & Multi-Track Chapter Compiler / 音轨 CUE 表与播客章节编译器

`superai-audio-cue-sheet-gen` parses and validates `.cue` audio cue sheets (`MM:SS:FF` at 75fps), converts bidirectionally between CUE, FFmetadata chapters, plain timestamp lists, and Podlove Simple Chapters JSON, and audits chapter timelines.

`superai-audio-cue-sheet-gen` 解析并校验 `.cue` 音轨表（75fps `MM:SS:FF` 帧精度），支持在 CUE、FFmetadata、时间戳清单与 Podlove Simple Chapters JSON 之间双向转换，并审计章节重叠与异常。

## Tools / 工具列表

1. **`parse_and_validate_cue`**: Parse a `.cue` sheet extracting disc/track metadata, `INDEX 00`/`01` timestamps, pregaps, and checking track ordering, duplicate track IDs, invalid frame counts (`>= 75`), and duration bounds.
   - 解析 `.cue` 表并提取专辑/音轨信息与 `INDEX 00/01` 时间戳，检查顺序、重复轨号、帧数越界与超长问题。
2. **`convert_chapters`**: Convert between `cue`, `ffmetadata`, `timestamps`, and `podlove_json` chapter representations.
   - 在 `cue`、`ffmetadata`、`timestamps`、`podlove_json` 四种章节格式间一键互转。
3. **`generate_cue_sheet`**: Build a clean `.cue` sheet from structured album metadata and track definitions.
   - 从结构化专辑与音轨清单生成规范 `.cue` 文件。
4. **`audit_chapter_timeline`**: Detect overlapping chapters, out-of-order starts, ultra-short tracks, empty titles, and chapters past total duration.
   - 检测章节重叠、乱序、过短音轨、空标题与超出总时长问题。

## CLI Usage / 命令行用法

```bash
python -m src.audio_cue_sheet_gen --list-tools
python -m src.audio_cue_sheet_gen --tool convert_chapters --args '{"content": "00:00 Intro\n02:15 Deep Dive\n07:30 Wrap Up", "source_format": "timestamps", "target_format": "podlove_json", "total_duration_sec": 600}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
