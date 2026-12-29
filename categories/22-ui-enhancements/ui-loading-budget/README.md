# Skeleton, Spinner & Latency Threshold QA (`ui-loading-budget`)

加载态骨架屏与耗时阈值策略审计器。

Pure Python 3.12 stdlib auditor evaluating asynchronous UI flows against established perceived-performance thresholds (`<150ms` instant, `150–1000ms` subtle spinner, `1–10s` layout-matched skeleton or determinate bar, `>10s` progress percentage + ETA + cancel button), checking anti-flicker delay/min-display timing, `aria-busy`, `prefers-reduced-motion`, and timeout recovery states.

纯 Python 3.12 标准库加载态审计工具，基于感知性能耗时分层模型评估防闪烁延迟、最短展示时间、`aria-busy`、减动效及超时重试设计。

## MCP Tools / 工具列表

1. **`recommend_loading_pattern`**: Recommends the ideal loading pattern (`none`, `spinner`, `skeleton`, `determinate_bar`), delay-before-show, min-display time, and cancel affordance for a given p50/p95 latency.
   根据预期耗时（p50/p95）推荐最优加载态模式及防闪烁延迟/最小显示时长。
2. **`audit_loading_specs`**: Audits a list of screen loading specs for anti-flicker mistakes, mismatched pattern vs latency, missing `aria-busy`/live labels, missing `reduced_motion`, and missing timeout fallback.
   批量审计界面加载规格中的闪烁陷阱、模式错配、无障碍缺失及超时兜底问题。
3. **`render_skeleton_svg`**: Generates a zero-CDN layout-matched placeholder SVG skeleton respecting `prefers-reduced-motion`.
   生成零外部 CDN、匹配布局结构的占位 SVG 骨架屏预览。
4. **`compute_flicker_savings`**: Estimates how many quick responses skip flashing a spinner when a `show_delay_ms` threshold is applied to a sample latency list.
   基于样本耗时列表估算增加防闪烁延迟后可消除的无效加载闪烁比例。

## CLI Usage / 命令行用法

```bash
python -m src.ui_loading_budget --list-tools
python -m src.ui_loading_budget --tool recommend_loading_pattern --args '{"p50_ms":800,"p95_ms":2400}'
python -m src.ui_loading_budget --tool audit_loading_specs --args '{"specs":[{"name":"feed","p95_ms":2200,"pattern":"spinner","show_delay_ms":0}]}'
python -m src.ui_loading_budget --tool compute_flicker_savings --args '{"latencies_ms":[80,120,140,400,900],"show_delay_ms":200}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
