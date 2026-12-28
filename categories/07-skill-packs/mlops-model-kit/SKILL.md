---
name: mlops-model-kit
description: Bilingual MLOps model-serving and lifecycle review skill for auditing training-serving skew, feature parity, shadow deploys, drift monitors, rollback, and model cards.
---

# MLOps Model-Serving Review Kit / MLOps 模型服务与生命周期评审技能包

## When to Use / 适用场景
- Promoting a trained ML/ranking/fraud/forecasting model from staging into production serving.
- Auditing post-launch model degradation, offline-online feature skew, or missing model cards.
- 在机器学习模型上线评审、影子流量验证、漂移监控建设与模型卡归档时使用。

## Workflow / 标准评审流程
1. **Audit Feature Parity / 审计特征一致性**: Call `audit_feature_parity` to check shared feature definitions, offline-vs-online skew tests, null-handling parity, and timestamped point-in-time joins.
2. **Audit Serving Rollout / 审计发布与回滚**: Call `audit_serving_rollout` to verify artifact checksum pinning, shadow-deploy validation, canary ramp, p95 latency SLA, and instant previous-version rollback.
3. **Audit Drift & Monitoring / 审计漂移监控**: Call `audit_drift_and_monitoring` for feature drift, prediction distribution drift, delayed-label quality metrics, retraining triggers, and alert owner.
4. **Audit Model Card / 审计模型卡**: Call `audit_model_card` to verify intended use, known limitations, evaluation metrics, slice/fairness checks, data lineage, and owner team.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_mlops_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **No training-serving skew**: Feature transforms shared or parity-tested across offline training and online serving.
- [ ] **Safe promotion**: Model artifact pinned by digest, shadow-tested first, instant rollback switch ready.
- [ ] **Drift observable**: Input/output drift monitors wired with owner alerts and retraining triggers.
- [ ] **Complete model card**: Intended use, limitations, metrics, data lineage, and owner documented.

## Example / 调用示例
```json
{
  "tool": "audit_model_card",
  "args": {
    "sections_present": ["intended_use", "limitations", "eval_metrics", "slice_checks", "data_lineage", "owner"]
  }
}
```
