# Production LLMOps Review Skill / 生产级 LLMOps 评审技能包

Offline production LLMOps review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线生产级 LLMOps 评审技能包，零网络调用，覆盖提示词版本化、CI 评测门禁、模型降级回退、成本上限、脱敏链路追踪及幻觉监控。

## Features / 核心特性
- **Prompt & eval gate audit**: Enforce versioned prompts, CI golden-set evals, structured-output validation, and pass-rate deltas.
- **Fallback & cost guardrails**: Verify secondary fallback routes, timeouts, `max_tokens` caps, per-tenant budgets, and spend alerts.
- **PII-safe tracing check**: Ensure PII redaction before trace export, bounded retention TTLs, correlation IDs, and feedback capture.
- **Hallucination monitoring**: Check groundedness/citation sampling, refusal-rate alerts, latency SLA, and owner assignment.
- **Markdown sign-off report**: Combine all sections into a clear production LLMOps readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_prompt_and_eval` | Audit prompt versioning, CI eval gates, schema checks, and regression thresholds. |
| `audit_fallbacks_and_cost` | Audit fallback models, timeouts, token caps, tenant budgets, and spend alerts. |
| `audit_pii_and_tracing` | Check PII redaction, trace retention TTL, correlation IDs, and user feedback. |
| `audit_hallucination_monitors` | Audit groundedness checks, refusal-rate monitors, latency SLA, and owners. |
| `render_llmops_review` | Render a Markdown production LLMOps review report. |

## CLI Usage / 命令行用法
```text
python -m src.llm_ops_skill --list-tools
python -m src.llm_ops_skill --tool audit_fallbacks_and_cost --args '{"fallback_model_configured":true,"timeout_sec":25,"max_tokens_capped":true,"per_tenant_budget_cap":true,"daily_spend_alert":true}'
```

## Python API / Python 调用示例
```python
from src.llm_ops_skill import handle_tool

res = handle_tool(
    "audit_prompt_and_eval",
    {"prompts_versioned": True, "ci_eval_gate": True, "output_schema_validated": True, "max_score_drop_pct": 1.0},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
