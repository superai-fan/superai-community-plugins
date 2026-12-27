# LLM Eval Regression & Release Gatekeeper / 大模型评测回归拦截与发版门禁

`superai-eval-ci-gatekeeper` is a pure-stdlib MCP plugin for gating LLM prompt/model releases against baseline evaluations across global metrics and data slices, flagging hard blockers and generating CI-ready Markdown reports.

本插件为纯 Python 3.12 标准库实现的大模型评测发版门禁工具，按全局指标与数据切片对比基线/候选版本，执行阈值拦截并生成可用于 CI 评论的 Markdown 报告。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `run_release_gate` | Compares baseline and candidate slice/metric results against declarative gate rules, returning `pass`, `warn`, or `block`. | 对照声明式门禁规则比较基线与候选评测指标及切片，输出 `pass`、`warn` 或 `block` 结论。 |
| `compare_slices` | Breaks down metric deltas per slice/category to expose hidden regressions masked by global averages. | 按数据切片拆解指标变化，暴露被全局均值掩盖的局部退化。 |
| `validate_gate_policy` | Audits a gate policy config for unknown directions, negative tolerances, and missing critical metric floors. | 审计门禁策略配置的指标方向、负容忍度与关键底线缺失问题。 |
| `render_ci_report_md` | Renders a concise Markdown release-gate scorecard suitable for PR comments and build logs. | 输出适合 PR 评论与构建日志的精简 Markdown 门禁报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_ci_gatekeeper --list-tools
python -m src.eval_ci_gatekeeper --tool run_release_gate --args '{"baseline":{"accuracy":0.9},"candidate":{"accuracy":0.85},"rules":[{"metric":"accuracy","direction":"higher_is_better","max_drop":0.02,"severity":"block"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
