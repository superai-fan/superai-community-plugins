# Subtitle CPS/WPM Readability & Line Breaker / 字幕阅读速度与智能断行精排器

`superai-subtitle-read-qa` audits SRT/VTT subtitle readability (CPS, WPM, CJK-aware visual line width, balance ratio, and shot-boundary clearance) and applies semantic two-line breaking and shot-cut snapping using pure Python stdlib.

`superai-subtitle-read-qa` 基于纯 Python 标准库实现 SRT/VTT 字幕可读性审计（CPS、WPM、兼容中文宽度的行长、两行平衡度、镜头切换净空）与语义断行、镜头边界吸附精排。

## Tools / 工具列表

1. **`audit_subtitle_readability`**: Audit every cue for CPS, WPM, visual line width, line count, balance ratio, and proximity to optional shot-change timestamps (`shot_cuts_ms`).
   - 审计每条字幕的 CPS、WPM、视觉行宽、行数、平衡度以及与镜头切换点的净空冲突。
2. **`rebalance_subtitle_lines`**: Reflow overly wide or unbalanced cues into balanced semantic two-line blocks (avoiding dangling English articles/prepositions and favoring punctuation breaks).
   - 将过长或失衡的字幕重排为语义合理的均衡双行，避免英文冠词/介词孤悬行尾。
3. **`snap_to_shot_boundaries`**: Snap subtitle start/end times to nearby video shot-change cuts or pull them back by minimum clearance (`clearance_ms`).
   - 将字幕起止点吸附至临近镜头切换点，或按最小净空安全回缩。
4. **`summarize_reading_profile`**: Compute percentile statistics (avg/p95/max CPS, WPM, cue duration, visual width) and readability grade (A–D).
   - 统计字幕阅读速度与时长分布（均值/P95/最大值）并输出 A–D 可读性评级。

## CLI Usage / 命令行用法

```bash
python -m src.subtitle_read_qa --list-tools
python -m src.subtitle_read_qa --tool audit_subtitle_readability --args '{"content": "1\n00:00:01,000 --> 00:00:03,000\nWelcome to our new audio studio launch.\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
