# OWASP SAMM & NIST SSDF SDLC Gate Auditor / OWASP SAMM 与 NIST SSDF 安全开发门禁审计器

Offline secure-SDLC maturity scorer and CI/CD release-gate evaluator inspired by OWASP SAMM and NIST SP 800-218 (SSDF). Covers `design`, `build`, `test`, `deploy`, and `incident` lifecycle stages with weighted scoring, blocking release-gate verdicts, and phased improvement plans. Pure Python 3.12 stdlib, zero network calls.

受 OWASP SAMM 与 NIST SP 800-218（SSDF）启发的离线安全开发生命周期成熟度评分与发布门禁审计器：覆盖设计、构建、测试、部署与事件响应五大阶段，支持加权评分、门禁阻断判定与阶段化改进计划。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **5 Lifecycle Stages**: Built-in practices mapped to both SAMM streams and NIST SSDF practice IDs across `design`, `build`, `test`, `deploy`, and `incident`.
- **Level 0-3 Maturity Scoring**: Evaluate practice adoption (`0=None`, `1=Ad-hoc`, `2=Repeatable`, `3=Optimized`) weighted by risk impact.
- **Release-Gate Verdict**: Enforce mandatory security gates before shipping (critical SAST/SCA, signed artifacts, SBOM, rollback plan, peer review).
- **Team Benchmark Comparison**: Roll up multiple engineering teams to spot org-wide lagging SDLC stages.
- **Upgrade Roadmap**: Rank lowest-effort, highest-leverage improvements to lift stage maturity.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_practices` | List SDLC practices mapped to SAMM and SSDF / 列出映射至 SAMM/SSDF 的实践项 |
| `score_ssdlc_maturity` | Score 0-3 maturity overall and per SDLC stage / 计算分阶段与总体成熟度评分 |
| `evaluate_release_gate` | Decide go/no-go verdict for a release candidate / 评估发布候选版本的门禁放行结果 |
| `compare_teams` | Compare SDLC maturity across engineering teams / 横向对比多团队安全开发成熟度 |
| `plan_maturity_upgrade` | Generate prioritized actions to reach target level / 生成达成目标等级的改进计划 |

## CLI Usage / 命令行用法

```bash
python -m src.ssdlc_gate_audit --list-tools
python -m src.ssdlc_gate_audit --tool list_practices --args '{"stage":"build"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_release_gate",
    {
        "tier": "production",
        "checks": {
            "peer_review": True,
            "sast_clean": True,
            "sca_clean": True,
            "sbom_attached": True,
            "signed_artifact": True,
            "rollback_tested": True,
        },
    },
)
print(res["ok"], res["result"]["verdict"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
