# Podcast Guest Prep Brief & Question Builder / 播客嘉宾访谈提纲与准备包生成器

`superai-podcast-guest-kit` generates structured podcast guest prep briefs, validates time-boxed interview question arcs, creates recording checklists, and drafts bilingual post-recording thank-you/promo kits using pure Python stdlib.

`superai-podcast-guest-kit` 基于纯 Python 标准库生成播客嘉宾准备简报、校验分时段访谈问题弧线、输出远程录制技术清单并生成双语录后致谢与宣发包。

## Tools / 工具列表

1. **`build_guest_brief`**: Compile a complete Markdown guest prep packet containing show info, guest intro, time-boxed question outline, and recording checklist.
   - 汇总节目信息、嘉宾介绍、分时段问题提纲与录制清单，生成 Markdown 嘉宾准备包。
2. **`validate_question_timing`**: Validate question durations against a target recording slot, checking warmup/core/closing balance, closed yes/no questions, and buffer margin.
   - 校验问题总时长与目标录时是否匹配，检查开场/核心/收尾比例、封闭式是非题与缓冲时间。
3. **`generate_tech_checklist`**: Generate tailored recording checklists for `remote`, `in_studio`, or `panel` formats covering audio, environment, backup tracks, and etiquette.
   - 按 `remote`/`in_studio`/`panel` 录制形态输出设备、环境、备轨与沟通清单。
4. **`build_thank_you_kit`**: Generate bilingual EN/ZH post-recording thank-you note and shareable episode promo snippets for guests.
   - 生成中英文录后致谢信与可供嘉宾直接转发的宣发短文案。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_guest_kit --list-tools
python -m src.podcast_guest_kit --tool generate_tech_checklist --args '{"format": "remote"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
