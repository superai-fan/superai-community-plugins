# Zero-Trust Service-Mesh Review Skill / 零信任服务网格评审技能包

Offline service-mesh and east-west mTLS review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线零信任服务网格与东西向 mTLS 评审技能包，零网络调用，覆盖工作负载身份、严格 mTLS、重试超时、流量切分、异常实例摘除与 Sidecar 资源开销评估。

## Features / 核心特性
- **Identity & mTLS auditor**: Check `STRICT` vs `PERMISSIVE` mode, SPIFFE workload identity, cert TTL rotation, default-deny L7 authz, and egress allowlists.
- **Mesh resilience checker**: Validate upstream timeouts, retry caps, outlier ejection, circuit breakers, and canary split totals summing to 100%.
- **Sidecar overhead estimator**: Compute fleet-wide CPU cores, RAM GB, and added p99 hop latency across pod counts.
- **Migration rollout checklist**: Emit a phased permissive-to-strict mTLS rollout checklist.
- **Markdown sign-off report**: Combine all sections into a clear service-mesh review artifact.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_mesh_identity` | Audit mTLS mode, workload identity, cert rotation TTL, authz, and egress control. |
| `audit_mesh_resilience` | Check timeouts, retries, outlier ejection, circuit breakers, and traffic-split sums. |
| `estimate_sidecar_overhead` | Estimate cluster-wide sidecar CPU/RAM footprint and p99 hop latency delta. |
| `build_mesh_rollout_checklist` | Generate a phased zero-trust service-mesh rollout checklist. |
| `render_mesh_review` | Render a Markdown zero-trust service-mesh review report. |

## CLI Usage / 命令行用法
```text
python -m src.zero_trust_mesh --list-tools
python -m src.zero_trust_mesh --tool estimate_sidecar_overhead --args '{"pod_count":200,"cpu_mcores_per_sidecar":50,"mem_mb_per_sidecar":64}'
```

## Python API / Python 调用示例
```python
from src.zero_trust_mesh import handle_tool

res = handle_tool(
    "audit_mesh_resilience",
    {"timeout_ms": 2000, "max_retries": 2, "retry_idempotent_only": True, "outlier_ejection": True, "circuit_breaker": True, "traffic_splits": [{"subset": "stable", "weight": 90}, {"subset": "canary", "weight": 10}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
