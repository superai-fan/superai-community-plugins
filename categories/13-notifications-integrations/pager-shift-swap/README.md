# On-Call Shift Swap & Coverage Validator / 值班换班冲突与连续值守合规校验器

`superai-pager-shift-swap` is a pure Python 3.12 stdlib MCP plugin that validates proposed on-call shift swaps against overlapping primary/secondary collisions, consecutive-shift fatigue caps, timezone ergonomics, and coverage gaps.

`superai-pager-shift-swap` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于校验值班换班申请的冲突、连续值守疲劳限制、时区适配度与覆盖空窗。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `validate_shift_swap` | Applies a proposed shift swap and checks collisions, rest-gap violations, and consecutive-hours caps. |
| `audit_schedule_coverage` | Scans an entire shift schedule for uncovered gaps, overlapping dual assignments, and load imbalance. |
| `suggest_swap_candidates` | Ranks eligible teammates who can take over a shift without introducing conflicts or fatigue violations. |
| `check_timezone_ergonomics` | Evaluates how well a shift window aligns with an engineer's local waking hours. |

## CLI Usage / 命令行用法

```bash
python -m src.pager_shift_swap --list-tools
python -m src.pager_shift_swap --tool audit_schedule_coverage --args '{"shifts":[{"id":"s1","owner":"alice","layer":"primary","start":"2026-10-05T00:00:00Z","end":"2026-10-06T00:00:00Z"}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`datetime`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
