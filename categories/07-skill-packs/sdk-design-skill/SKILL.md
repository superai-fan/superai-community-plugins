---
name: sdk-design-skill
description: Bilingual public SDK and client-library ergonomics review skill for auditing naming, typed errors, retries/cancellation, pagination iterators, SemVer stability, and quickstart checklists.
---

# Public SDK Ergonomics Review Skill / 公共 SDK 与客户端库评审技能包

## When to Use / 适用场景
- Before releasing a v1.0 or major version of a Python, TypeScript, Go, or Rust public SDK.
- Reviewing developer experience (DX) friction: cryptic errors, unbounded retries, clumsy pagination, or stale quickstarts.
- 在发布公共 SDK 或客户端库前，评审命名一致性、类型化错误、重试取消、分页迭代与文档体验。

## Workflow / 标准评审流程
1. **Audit API Surface / 审计接口表面**: Call `audit_sdk_surface` to verify consistent casing, typed error hierarchy, request-ID exposure, and concise parameter counts.
2. **Audit Resilience / 审计韧性与取消语义**: Call `audit_sdk_resilience` to check explicit default timeouts, exponential backoff + jitter, idempotency keys on writes, cancellation support, and safe retry codes.
3. **Audit Pagination & SemVer / 审计分页与版本规范**: Call `audit_pagination_and_semver` to validate auto-pagination iterators, opaque cursors, SemVer commitment, deprecation notices, and changelog hygiene.
4. **Audit DX Quickstart / 审计快速上手文档**: Call `audit_sdk_dx_quickstart` to confirm a runnable 5-minute quickstart, clear auth setup, full API reference, and troubleshooting guide.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_sdk_review` to generate a Markdown ergonomics review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Idiomatic & typed**: Consistent naming, zero leaked raw transport errors, structured exception fields (`code`, `status`, `request_id`).
- [ ] **Safe retries & cancellation**: Bounded default timeouts, jittered backoff on `429`/`5xx`, idempotency keys for mutations, cancellation token/context passed cleanly.
- [ ] **Ergonomic pagination**: Lazy iterators wrap opaque cursor pages cleanly.
- [ ] **Predictable SemVer & docs**: Clear stability policy, deprecation warnings, and copy-paste 5-minute quickstart.

## Example / 调用示例
```json
{
  "tool": "audit_sdk_resilience",
  "args": {
    "default_timeout_sec": 30,
    "exponential_backoff_jitter": true,
    "supports_cancellation": true,
    "supports_idempotency_key": true,
    "max_retries": 3,
    "retryable_statuses": [429, 502, 503, 504]
  }
}
```
