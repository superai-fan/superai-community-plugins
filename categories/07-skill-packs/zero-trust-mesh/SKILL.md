---
name: zero-trust-mesh
description: Bilingual service-mesh and east-west mTLS review skill for auditing workload identity, retries/timeouts, traffic splitting, outlier ejection, sidecar overhead, and rollout checklists.
---

# Zero-Trust Service-Mesh Review Skill / 零信任服务网格评审技能包

## When to Use / 适用场景
- Onboarding microservices into Istio/Linkerd/Envoy/Cilium service meshes with east-west mTLS.
- Migrating from `PERMISSIVE` to `STRICT` mTLS, tuning canary splits, or sizing sidecar CPU/RAM overhead.
- 在服务网格接入、东西向 mTLS 严格模式切换、异常摘除调优与 Sidecar 容量评估时使用。

## Workflow / 标准评审流程
1. **Audit Mesh Identity & mTLS / 审计身份与 mTLS**: Call `audit_mesh_identity` to check `STRICT` mTLS mode, SPIFFE/workload identity binding, cert rotation interval, default-deny authorization policies, and egress restrictions.
2. **Audit Traffic Resilience / 审计流量韧性**: Call `audit_mesh_resilience` to validate explicit timeouts, bounded retries, outlier ejection, circuit breakers, and canary traffic splits summing to 100%.
3. **Estimate Sidecar Overhead / 估算 Sidecar 开销**: Call `estimate_sidecar_overhead` across pod count, CPU millicores, RAM MB, and added p99 hop latency.
4. **Build Rollout Checklist / 生成上线清单**: Call `build_mesh_rollout_checklist` tailored to permissive-to-strict mTLS migration.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_mesh_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Strict east-west mTLS**: `STRICT` mode enabled with short-lived rotated workload certificates (<= 24h TTL).
- [ ] **Default-deny L4/L7 policy**: Explicit allowlists govern service-to-service and egress communication.
- [ ] **Safe retries & ejection**: Bounded timeouts, low retry caps, outlier ejection configured, canary splits sum to 100%.
- [ ] **Sidecar budget accounted**: Added CPU/RAM and hop-latency overhead planned before cluster rollout.

## Example / 调用示例
```json
{
  "tool": "audit_mesh_identity",
  "args": {
    "mtls_mode": "strict",
    "workload_identity_spiffe": true,
    "cert_ttl_hours": 24,
    "default_deny_authz": true,
    "egress_controlled": true
  }
}
```
