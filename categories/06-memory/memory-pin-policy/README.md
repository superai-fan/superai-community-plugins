# Memory Pin Governance Policy / 置顶记忆治理评估器

Pure-Python (stdlib only, zero network) pinned-memory governance evaluator enforcing count/token/protected-ratio budgets, detecting stale or superseded pins, ranking unpin candidates, and reconciling compliant pin sets.

纯 Python（仅标准库、零网络）置顶记忆治理工具，用于强制执行数量/Token/受保护上下文占比预算、识别过期或被取代的置顶项、排序取消置顶候选并生成合规置顶集合。

## Features / 核心特性

- **Multi-Dimensional Budget Gates**: Enforces `max_pin_count`, `max_pin_tokens`, `max_protected_ratio`, and per-namespace limits.
- **Stale & Superseded Detection**: Catches expired entries, idle pins, explicit `superseded_by` references, and older topic versions.
- **Unpin Candidate Ranking**: Scores retention value from importance, recent hits, freshness, token efficiency, and staleness penalty while reporting cumulative tokens freed.
- **Automated Reconciliation**: Produces a compliant pin set while protecting immutable `system_locked` entries.
- **Governance Scorecard**: Emits a 0–100 hygiene score, stale rate, namespace concentration, and missing-rationale warnings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `evaluate_pin_budget` | Check count, token, ratio, and namespace caps | 检查置顶数量、Token 与占比预算 |
| `detect_stale_and_superseded` | Find expired, idle, or superseded pins | 检测过期、闲置或被取代置顶项 |
| `rank_unpin_candidates` | Rank unpin order with cumulative tokens freed | 排序取消置顶候选与释放空间 |
| `reconcile_pin_set` | Trim pins to satisfy hard budgets safely | 自动裁剪生成合规置顶记忆集 |
| `audit_pin_governance` | Compute governance scorecard and actions | 输出置顶治理评分与修复建议 |

## CLI Usage / 命令行用法

```bash
python -m src.memory_pin_policy --list-tools
python -m src.memory_pin_policy --tool evaluate_pin_budget --args '{"pins":[{"id":"p1","tokens":200}],"max_pin_tokens":500,"context_window_tokens":4000}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

pins = [
    {"id": "p1", "topic": "auth", "version": 1, "tokens": 200, "idle_days": 90, "importance": 0.4},
    {"id": "p2", "topic": "auth", "version": 2, "tokens": 180, "idle_days": 1, "importance": 0.9},
]
res = handle_tool("detect_stale_and_superseded", {"pins": pins})
print(res["result"]["findings"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
