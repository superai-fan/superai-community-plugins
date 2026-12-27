# Conversation Turn-Taking & Pacing Visualizer / 对话轮次交替与节奏热力可视化器

`superai-dialogue-pace-map` analyzes multi-speaker turn transitions, response-gap latencies, overlaps, monologue spikes, and exports standalone zero-CDN SVG conversation timelines using pure Python stdlib.

`superai-dialogue-pace-map` 基于纯 Python 标准库分析多人对话的轮次切换、接话延迟、重叠抢话与超长独白，并导出零外部 CDN 的独立 SVG 对话时间轴图。

## Tools / 工具列表

1. **`analyze_turn_taking`**: Compute turn switch rate, alternation index, avg/median response gap, overlap count, and per-speaker share.
   - 计算轮次切换频次、交替活跃度、平均/中位接话间隙、重叠数与各说话人占比。
2. **`detect_monologue_spikes`**: Merge consecutive same-speaker turns and flag uninterrupted monologue runs exceeding `max_monologue_sec`.
   - 合并连续同说话人发言并标记超过阈值的长独白片段。
3. **`build_transition_matrix`**: Construct the directed `speaker_A -> speaker_B` turn-transition count and probability matrix.
   - 构建说话人有向转移计数与概率矩阵。
4. **`render_timeline_svg`**: Render a standalone zero-CDN horizontal swimlane SVG timeline showing speaker turns and monologue highlights.
   - 渲染零外部依赖的横向泳道 SVG 对话节奏时间轴图。

## CLI Usage / 命令行用法

```bash
python -m src.dialogue_pace_map --list-tools
python -m src.dialogue_pace_map --tool render_timeline_svg --args '{"turns": [{"speaker": "Alice", "start_sec": 0, "end_sec": 8}, {"speaker": "Bob", "start_sec": 8.2, "end_sec": 15}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
