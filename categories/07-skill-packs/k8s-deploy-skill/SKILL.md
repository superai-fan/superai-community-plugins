---
name: k8s-deploy-skill
description: Kubernetes deployment readiness review skill: audit probes, CPU/memory bounds, PDB, HPA, topology spread, and securityContext checklists; score compliance and emit pre-prod sign-off reports. / Kubernetes 部署就绪评审技能包。
---

# Kubernetes Deploy Review Skill / K8s 部署评审技能包

Use this skill during pre-production Kubernetes deployment reviews to verify reliability, autoscaling, availability, and container security hygiene.
在 Kubernetes 服务上线前开展可靠性、弹性伸缩、高可用与容器安全上下文评审时使用本技能。

## Six Readiness Pillars / 六大就绪维度

1. **Health Probes**: Configure both `readinessProbe` and `livenessProbe` (plus `startupProbe` for slow boots).
2. **Resource Bounds**: Set explicit CPU/memory reservations and memory limits to prevent noisy neighbors and OOM storms.
3. **Disruption Safety (PDB)**: Define a `PodDisruptionBudget` (`minAvailable` or `maxUnavailable`) for voluntary drains.
4. **Autoscaling (HPA)**: Pair `HorizontalPodAutoscaler` (`minReplicas >= 2`) with sane utilization targets.
5. **Topology Spread**: Distribute replicas across failure zones via `topologySpreadConstraints` or pod anti-affinity.
6. **Hardened `securityContext`**: Run non-root, drop Linux capabilities, set `readOnlyRootFilesystem`, and disallow privilege escalation.

## Recommended Workflow / 推荐工作流

1. **Audit Deployment (`audit_deployment`)**: Evaluate a workload spec dict against all six pillars and flag blockers/warnings.
2. **Build Checklist (`build_k8s_checklist`)**: Generate a tailored pre-production review checklist by tier (`tier0`-`tier3`).
3. **Check Security Context (`audit_security_context`)**: Inspect container privilege/user/filesystem/capability flags.
4. **Score Readiness (`score_readiness`)**: Compute a 0-100 score (`A`-`D`) and gate verdict (`approved`/`needs_fixes`/`blocked`).
5. **Emit Sign-Off Report (`render_signoff_report`)**: Render a clean Markdown pre-prod readiness sign-off report.

## Example / 示例

```python
from src.k8s_deploy_skill import handle_tool

out = handle_tool(
    "audit_deployment",
    {
        "spec": {
            "name": "orders-api",
            "replicas": 3,
            "image": "registry.example.com/orders-api:1.4.2",
            "has_readiness_probe": True,
            "has_liveness_probe": True,
            "cpu_reservation": "250m",
            "memory_reservation": "256Mi",
            "memory_limit": "512Mi",
            "has_pdb": True,
            "has_hpa": True,
            "has_topology_spread": True,
        }
    },
)
print(out["result"]["score"])
```
