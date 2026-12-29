# Release Runbook Kit / 发布清单与回滚手册技能包

Pure-Python 3.12 stdlib production release checklist, SLO bake-gate verifier, sign-off auditor, blast-radius scorer, and rollback runbook builder.
纯 Python 3.12 标准库实现的生产发布清单、SLO 观察期门禁校验、签字审计、爆炸半径评分与回滚手册生成技能包。

- Homepage: <https://superai.fan/plugins/release-runbook-kit>
- License: MIT

## Features / 核心功能

- **Tailored Checklists**: Builds `pre_flight`, `canary`, `promote`, and `rollback` checklists based on service tier (`tier0`-`tier3`) and change type.
  **分级检查清单**：按服务等级与变更类型生成预检、灰度、全量与回滚清单。
- **SLO Bake Gate Verification**: Evaluates error rate, p95/p99 latency, saturation, and bake duration against targets, recommending `promote`, `hold`, or `rollback`.
  **SLO 门禁校验**：自动判定灰度指标是否满足放量或回滚条件。
- **Sign-Off & SoD Audit**: Checks required role approvals (`release_owner`, `oncall_sre`, `qa_verifier`, `security_reviewer`, `dba`) and flags self-approval conflicts.
  **签字与职责分离审计**：检查关键角色签批并识别自批冲突。
- **Blast-Radius Scoring**: Computes a 0-100 blast-radius score and recommends a matching canary ramp schedule.
  **爆炸半径评分**：评估影响范围并推荐安全灰度节奏。
- **Markdown Runbook Export**: Combines all gates and checklists into a clean, shareable release runbook.
  **Markdown 手册导出**：生成可直接用于变更窗口的执行手册。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_checklists` | Generate pre-flight, canary, promote, and rollback checklists. |
| `verify_slo_gates` | Verify canary/bake metrics against SLO thresholds. |
| `audit_signoffs` | Validate required role sign-offs and detect self-approvals. |
| `compute_blast_radius` | Score release blast radius and recommend canary stages. |
| `render_release_runbook` | Export a complete Markdown production release and rollback runbook. |

## CLI Usage / 命令行用法

```bash
python -m src.release_runbook_kit --list-tools
python -m src.release_runbook_kit --tool compute_blast_radius --args '{"tier": "tier1", "regions": 2, "dependents": 4}'
```

## Python API Example / Python 调用示例

```python
from src.release_runbook_kit import handle_tool

out = handle_tool("build_checklists", {"service": "checkout-api", "tier": "tier1", "change_type": "app_deploy"})
print(out["ok"], len(out["result"]["pre_flight"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
