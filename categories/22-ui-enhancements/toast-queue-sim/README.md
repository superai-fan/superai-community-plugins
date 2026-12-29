# Notification Toast Queue & Focus-Safe Simulator (`superai-toast-queue-sim`)

## English

Pure Python 3.12 standard-library MCP plugin for simulating toast notification queues, deduplication windows, hover-pause timer extension, ARIA live-region politeness, and zero-CDN SVG timelines.

### Tools

- `simulate_toast_queue`: Run a deterministic discrete-event simulation of concurrent toasts with `max_visible`, priority/FIFO promotion, `dedupe_window_ms` coalescing, hover-pause windows, and collision metrics.
- `audit_live_region_policy`: Validate notification policies against focus-safety and WCAG guidelines (`polite` vs `assertive`, focus-steal traps, reading time floors, hover-pause, sticky actionable errors).
- `recommend_toast_duration`: Calculate reading-speed-aware auto-dismiss durations for English and CJK messages with severity and action-button bonuses.
- `render_timeline_svg`: Export a self-contained zero-CDN SVG Gantt timeline visualizing queued, visible, and paused toast intervals.

### CLI Usage

```bash
python -m src.toast_queue_sim --list-tools
python -m src.toast_queue_sim --tool simulate_toast_queue --args '{"events":[{"id":"t1","message":"Saved","severity":"success","created_ms":0,"duration_ms":3000},{"id":"t2","message":"Saved","severity":"success","created_ms":800,"duration_ms":3000}],"max_visible":3}'
python -m src.toast_queue_sim --tool audit_live_region_policy --args '{"max_visible":3,"steals_focus":false,"pause_on_hover":true}'
python -m src.toast_queue_sim --tool recommend_toast_duration --args '{"message":"Document exported successfully","severity":"success","has_action":true}'
python -m src.toast_queue_sim --tool render_timeline_svg --args '{"events":[{"id":"t1","message":"Saved","severity":"info","created_ms":0,"duration_ms":4000}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的消息气泡队列与焦点安全模拟器，零外部依赖、零 CDN 资源。

### 工具列表

- `simulate_toast_queue`：模拟并发消息气泡的堆叠限制、去重窗口合并、队列排队等待、悬停暂停与碰撞/溢出指标统计。
- `audit_live_region_policy`：审计通知策略的 ARIA `polite`/`assertive` 分级、焦点抢占风险、最短阅读时长、悬停暂停与错误常驻要求。
- `recommend_toast_duration`：根据中英文消息长度、严重等级和是否包含操作按钮计算推荐自动关闭时长。
- `render_timeline_svg`：输出零 CDN、自包含的内联 SVG 甘特时间轴。

### 命令行用法

```bash
python -m src.toast_queue_sim --list-tools
python -m src.toast_queue_sim --tool recommend_toast_duration --args '{"message":"文件已保存成功，点击查看详情","severity":"success","has_action":true}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
