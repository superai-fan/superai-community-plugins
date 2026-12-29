# Release-Train Coordination Kit / 发布列车协同治理技能包

Offline release-train coordination skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线发布列车协同治理技能包，零网络调用，覆盖切分支排期验证、代码冻结与 Cherry-Pick 门禁、灰度观察指标评估与 Go/No-Go 干系人签核简报生成。

## Features / 核心特性
- **Train schedule validator**: Verify ISO date ordering (`branch_cut`, `code_freeze`, `canary_start`, `ga_launch`) and minimum bake buffer.
- **Cherry-pick gatekeeper**: Enforce ticket IDs, release-manager approval, passing tests, risk rating, and freeze-exception notes.
- **Bake criteria evaluator**: Check soak duration, crash-free %, error rate, p95 latency delta, and open Sev1/Sev2 counts.
- **Stakeholder sign-off matrix**: Track approvals, pending reviews, blockers, and waivers across required teams.
- **Markdown Go/No-Go brief**: Emit a ready-to-share release decision brief.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `validate_train_schedule` | Validate release-train milestone ordering and minimum bake window. |
| `audit_cherry_picks` | Audit post-freeze cherry-pick requests for approval, tests, and risk controls. |
| `evaluate_bake_criteria` | Evaluate canary soak metrics against Go/No-Go quality thresholds. |
| `check_go_nogo_signoffs` | Check required stakeholder team approvals, waivers, and blockers. |
| `render_train_brief` | Render a Markdown Go/No-Go release-train decision brief. |

## CLI Usage / 命令行用法
```text
python -m src.release_train_kit --list-tools
python -m src.release_train_kit --tool evaluate_bake_criteria --args '{"soak_hours":24,"crash_free_pct":99.95,"error_rate_pct":0.1,"open_sev1":0,"open_sev2":0}'
```

## Python API / Python 调用示例
```python
from src.release_train_kit import handle_tool

res = handle_tool(
    "validate_train_schedule",
    {"train_id": "2026.12.W4", "branch_cut": "2026-12-20", "code_freeze": "2026-12-21", "canary_start": "2026-12-22", "ga_launch": "2026-12-25"},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
