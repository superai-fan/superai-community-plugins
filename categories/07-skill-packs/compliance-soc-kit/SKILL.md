---
name: compliance-soc-kit
description: Bilingual audit-evidence and SOC 2/ISO 27001 readiness review skill for scoping, control owners, automated evidence, exceptions, and walkthrough prep.
---

# SOC2 & ISO27001 Readiness Review Kit / SOC2/ISO27001 合规审计准备技能包

## When to Use / 适用场景
- Preparing internal engineering/security teams for SOC 2 Type I/II or ISO/IEC 27001 certification audits.
- Tracking evidence automation ratios, stale control artifacts, open policy exceptions, and auditor walkthroughs.
- 在 SOC 2/ISO 27001 内审与外审准备、取证自动化评估、豁免台账清理及访谈演练时使用。

## Workflow / 标准评审流程
1. **Audit Scope & Owners / 审计范围与负责人**: Call `audit_scope_and_owners` to verify in-scope system inventory, subprocessor list, named control owners, and review cadence.
2. **Audit Evidence Automation / 审计自动化取证**: Call `audit_evidence_automation` to compute automated vs manual evidence %, flag stale/missing artifacts, and confirm immutable timestamping.
3. **Audit Exceptions & Waivers / 审计豁免台账**: Call `audit_exceptions_waivers` to verify executive approval, compensating controls, and unexpired due dates.
4. **Build Walkthrough Prep / 生成访谈清单**: Call `build_walkthrough_prep` tailored to `soc2_type2` or `iso27001`.
5. **Render Readiness Report / 输出准备报告**: Call `render_compliance_review` to generate a Markdown readiness report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Bounded & owned scope**: Every in-scope service and control maps to a named owner and review cadence.
- [ ] **Fresh automated evidence**: >= 70% of evidence automated, timestamped, and refreshed within 90 days.
- [ ] **Governed exceptions**: Zero expired waivers; every active exception has an approver and compensating control.
- [ ] **Walkthrough rehearsed**: Demo scripts, population lists, and ticketing logs staged prior to auditor fieldwork.

## Example / 调用示例
```json
{
  "tool": "audit_evidence_automation",
  "args": {
    "controls": [
      {"id": "CC6.1", "automated": true, "fresh": true, "timestamped": true},
      {"id": "CC7.2", "automated": true, "fresh": true, "timestamped": true}
    ]
  }
}
```
