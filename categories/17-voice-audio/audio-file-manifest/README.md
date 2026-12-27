# Podcast Season & Asset Release Manifest QA / 播客季播音频资产与发布清单质检器

`superai-audio-file-manifest` audits podcast season release manifests for episode numbering continuity, cross-OS filename safety, audio technical consistency (bitrate/sample rate/channels/duration), cover-art specs, and publishing schedule gaps using pure Python stdlib.

`superai-audio-file-manifest` 审计播客季播发布清单中的剧集编号连续性、跨平台文件名安全、码率/采样率/声道/时长一致性、封面尺寸规格与更新排期断档。

## Tools / 工具列表

1. **`audit_season_manifest`**: Run full release readiness checks across episode numbering, filenames, technical specs, cover art, and schedule cadence, returning a 0–100 score.
   - 对季播清单执行编号、文件名、音频技术参数、封面规格与排期全量质检并输出 0–100 分评分。
2. **`lint_audio_filenames`**: Check episode filenames for spaces, uppercase drift, non-ASCII characters, illegal Windows/POSIX characters, reserved names, and audio extensions.
   - 检查音频文件名是否含空格、非法字符、保留名、非标准后缀并给出规范化建议。
3. **`audit_publish_schedule`**: Validate ISO `YYYY-MM-DD` publish dates for chronological order, duplicate dates, and missed cadence gaps (`weekly`, `biweekly`, `monthly`).
   - 校验发布日期顺序、重复排期以及相对于更新周期的断档缺口。
4. **`validate_cover_art_specs`**: Verify cover art metadata against Apple/Spotify podcast specs (square 1400–3000px, RGB color mode, JPEG/PNG, size bounds, HTTPS URL).
   - 核验播客封面元数据是否满足平台规范（1400–3000px 正方形、RGB、JPG/PNG、体积上限与 HTTPS）。

## CLI Usage / 命令行用法

```bash
python -m src.audio_file_manifest --list-tools
python -m src.audio_file_manifest --tool lint_audio_filenames --args '{"filenames": ["s01e01_intro.mp3", "My Bad File?.wav"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
