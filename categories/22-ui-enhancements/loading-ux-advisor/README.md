# Perceived-Latency & Progress UX Pattern Lab (`superai-loading-ux-advisor`)

## English

Pure Python 3.12 standard-library MCP plugin for mapping operation latency distributions (`100ms` / `1s` / `10s+` thresholds) to optimal UI feedback patterns, auditing spinner anti-flicker configs, and generating bilingual staged progress messages.

### Tools

- `recommend_loading_pattern`: Recommend `instant`, `optimistic_subtle`, `skeleton`, `inline_spinner`, `determinate_bar`, or `background_job` based on `p50_ms` / `p95_ms`, layout predictability, and cancellability.
- `audit_spinner_config`: Validate `delay_show_ms`, `min_visible_ms`, `aria-busy`, `role="status"`, timeout guidance, and `prefers-reduced-motion` safety.
- `compute_latency_percentiles`: Compute `p50`/`p90`/`p95`/`p99` and threshold bucket distribution from raw millisecond samples and auto-select the recommended loading pattern.
- `generate_staged_progress_copy`: Generate bilingual EN/ZH multi-stage progress status labels for long-running tasks.

### CLI Usage

```bash
python -m src.loading_ux_advisor --list-tools
python -m src.loading_ux_advisor --tool recommend_loading_pattern --args '{"p50_ms":850,"p95_ms":1900,"layout_known":true}'
python -m src.loading_ux_advisor --tool audit_spinner_config --args '{"delay_show_ms":0,"min_visible_ms":100,"has_aria_busy":false}'
python -m src.loading_ux_advisor --tool compute_latency_percentiles --args '{"samples_ms":[120,240,350,800,1500,2900]}'
python -m src.loading_ux_advisor --tool generate_staged_progress_copy --args '{"task_name":"Report export","expected_ms":12000}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的感知延迟阈值与加载反馈模式顾问，零外部依赖、零网络请求。

### 工具列表

- `recommend_loading_pattern`：根据 `p50_ms`/`p95_ms` 耗时、布局是否已知以及是否支持取消，推荐即时反馈、乐观更新、骨架屏、内联 Spinner、确定进度条或后台任务模式。
- `audit_spinner_config`：检查加载指示器的延迟出现、最短停留防闪烁、ARIA 无障碍与减弱动效配置。
- `compute_latency_percentiles`：从原始毫秒采样计算分位数与阈值占比，并给出推荐反馈策略。
- `generate_staged_progress_copy`：为长耗时任务生成分阶段中英双语进度提示文案。

### 命令行用法

```bash
python -m src.loading_ux_advisor --list-tools
python -m src.loading_ux_advisor --tool recommend_loading_pattern --args '{"p50_ms":12000,"p95_ms":20000,"determinate":true}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
