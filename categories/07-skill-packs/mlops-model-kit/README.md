# MLOps Model-Serving Review Kit / MLOps 模型服务与生命周期评审技能包

Offline MLOps model-serving and lifecycle review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 MLOps 模型服务与生命周期评审技能包，零网络调用，覆盖训练-推理偏差、特征一致性、影子部署、漂移监控、一键回滚与模型卡完整性审查。

## Features / 核心特性
- **Feature parity audit**: Catch offline-online skew traps, unshared transforms, missing point-in-time joins, and null-handling mismatches.
- **Serving rollout checker**: Verify digest-pinned artifacts, shadow deployments, canary stages, latency SLA, and instant rollback.
- **Drift monitoring auditor**: Validate input/prediction drift monitors, delayed ground-truth tracking, retrain triggers, and owner routing.
- **Model card completeness**: Score presence of intended use, limitations, eval metrics, slice checks, data lineage, and owner team.
- **Markdown sign-off report**: Combine all sections into a clear ML production-readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_feature_parity` | Audit shared transforms, offline-online skew tests, and point-in-time joins. |
| `audit_serving_rollout` | Check artifact pinning, shadow deploys, canary ramp, latency SLA, and rollback. |
| `audit_drift_and_monitoring` | Audit feature/prediction drift monitors, label tracking, and alert owners. |
| `audit_model_card` | Validate required model-card sections for completeness and governance. |
| `render_mlops_review` | Render a Markdown MLOps model-serving & lifecycle review report. |

## CLI Usage / 命令行用法
```text
python -m src.mlops_model_kit --list-tools
python -m src.mlops_model_kit --tool audit_model_card --args '{"sections_present":["intended_use","limitations","eval_metrics","slice_checks","data_lineage","owner"]}'
```

## Python API / Python 调用示例
```python
from src.mlops_model_kit import handle_tool

res = handle_tool(
    "audit_serving_rollout",
    {"artifact_digest_pinned": True, "shadow_deploy_completed": True, "canary_enabled": True, "instant_rollback_ready": True, "p95_latency_ms": 45, "latency_sla_ms": 100},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
