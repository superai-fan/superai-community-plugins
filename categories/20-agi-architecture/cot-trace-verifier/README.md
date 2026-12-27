# CoT Trace Verifier (`superai-cot-trace-verifier`)

Pure-Python 3.12 standard-library structured reasoning-trace auditor with safe AST arithmetic verification.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Checks sequential step numbering for duplicates, non-monotonic jumps, and missing indices.
- Audits premise-to-conclusion citation links, flagging dangling references, forward citations, and uncited conclusions.
- Detects contradiction heuristics (polarity flips across overlapping subjects) and unsupported-claim language.
- Verifies inline arithmetic equations using a strict AST operator walker (pure math nodes only, capped exponents).

## 功能特点（中文）

- 检查推理步骤编号的连续性、重复项与跳号问题。
- 审计前提-结论引用关系，标记悬空引用、前向引用及缺乏依据的结论步骤。
- 提供矛盾启发式检测（重叠主题上的极性反转）与无支撑断言识别。
- 使用受限 AST 算术节点遍历器校验推理过程中的数值等式（支持幂运算上限保护）。

## Tools

| Tool | Description |
| --- | --- |
| `verify_trace` | Run full audit over structured reasoning steps (numbering, citations, contradictions, unsupported claims, arithmetic). |
| `check_arithmetic_claims` | Extract and verify arithmetic equations from text lines using safe AST math. |
| `audit_citation_links` | Inspect premise-to-conclusion citation integrity across reasoning steps. |

## CLI Usage

```bash
python src/cot_trace_verifier.py --list-tools
python src/cot_trace_verifier.py --tool check_arithmetic_claims --args '{"equations": ["12 * 3 + 4 = 40"]}'
```
