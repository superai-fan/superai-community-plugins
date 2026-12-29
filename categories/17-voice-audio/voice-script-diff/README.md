# Voiceover Script Revision & Pickup Tracker / 配音脚本修订与补录清单追踪器

`superai-voice-script-diff` compares two revisions of a voiceover script to isolate exact studio pickup lines, preserve unchanged take IDs, compute bilingual duration deltas, and estimate recording pickup session cost using pure Python stdlib.

`superai-voice-script-diff` 对比两版配音脚本，精准定位需要补录的新增/修改/删除台词，输出可沿用的旧音轨 ID、中英文时长变化与补录工时费用估算。

## Tools / 工具列表

1. **`diff_voice_scripts`**: Diff two voiceover scripts (supports `[CUE_ID] Speaker: Line` or plain lines) returning changed/added/deleted cues, word-level change spans, unchanged take IDs, and delta duration.
   - 比对两版配音脚本，返回新增/修改/删除台词、词级差异与无需重录的保留音轨列表。
2. **`build_pickup_sheet`**: Render a ready-to-read Markdown studio pickup sheet grouped by speaker with context cues and unchanged-take summary.
   - 按配音演员分组输出 Markdown 补录执行单，附带前后衔接提示与保留列表。
3. **`estimate_pickup_cost`**: Estimate studio pickup duration (with retake factor) and cost from pickup cues.
   - 根据补录条目与重录系数估算补录时长及棚录费用。
4. **`verify_take_coverage`**: Audit recorded take IDs against the latest script revision to flag missing pickups and obsolete stale takes.
   - 核对已有录音音轨 ID 与最新脚本的一致性，识别漏录与过期作废音轨。

## CLI Usage / 命令行用法

```bash
python -m src.voice_script_diff --list-tools
python -m src.voice_script_diff --tool diff_voice_scripts --args '{"old_script": "[C01] Host: Hello.\n[C02] Host: Launch is Monday.", "new_script": "[C01] Host: Hello.\n[C02] Host: Launch is Friday."}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
