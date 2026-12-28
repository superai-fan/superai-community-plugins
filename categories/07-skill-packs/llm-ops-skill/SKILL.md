---
name: llm-ops-skill
description: Bilingual production LLMOps review skill for auditing prompt versioning, eval gates, fallbacks, cost caps, PII tracing, and hallucination monitors.
---

# Production LLMOps Review Skill / 生产级 LLMOps 评审技能包

## When to Use / 适用场景
- Promoting an LLM-powered feature, RAG assistant, or multi-step agent into production traffic.
- Auditing prompt-change regressions, provider outage fallbacks, runaway token bills, or PII leakage in traces.
- 在大模型应用上线前评审提示词版本管理、自动化评测门禁、降级路由、成本熔断与幻觉监控。

## Workflow / 标准评审流程
1. **Audit Prompt & Eval Gates / 审计提示词与评测门禁**: Call `audit_prompt_and_eval` to verify versioned prompts, CI golden-set evals, structured-output schema checks, and regression thresholds.
2. **Audit Fallbacks & Cost Caps / 审计回退与成本上限**: Call `audit_fallbacks_and_cost` for secondary provider/model fallback, timeouts, `max_tokens` limits, per-tenant budget caps, and spend alerts.
3. **Audit PII & Tracing / 审计脱敏追踪**: Call `audit_pii_and_tracing` to confirm PII redaction before telemetry export, bounded trace retention, correlation IDs, and user-feedback capture.
4. **Audit Hallucination Monitors / 审计幻觉监控**: Call `audit_hallucination_monitors` for groundedness/citation sampling, refusal-rate tracking, p95 latency SLA, and owner alerts.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_llmops_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Versioned & gated prompts**: Prompts stored with version IDs and gated by golden-set evals in CI.
- [ ] **Resilient & cost-bounded**: Secondary fallback model wired, `max_tokens` capped, per-tenant spend limits enforced.
- [ ] **PII-safe observability**: Sensitive fields redacted before trace storage with explicit retention TTL.
- [ ] **Quality monitored live**: Groundedness/hallucination and refusal-rate monitors alert named owners.

## Example / 调用示例
```json
{
  "tool": "audit_fallbacks_and_cost",
  "args": {
    "fallback_model_configured": true,
    "timeout_sec": 30,
    "max_tokens_capped": true,
    "per_tenant_budget_cap": true,
    "daily_spend_alert": true
  }
}
```
