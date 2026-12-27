# CI/CD Speed & Reliability Review Skill / CI/CD 效率与可靠性评审技能包

Offline CI/CD speed and reliability review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 CI/CD 速度与可靠性评审技能包，零网络调用，覆盖依赖缓存、测试分片、构建隔离与制品签名、偶现用例隔离及部署门禁审计。

## Features / 核心特性
- **CI speed auditor**: Compare PR p95 duration against target and verify caching, test sharding, parallel jobs, and path filters.
- **Hermeticity & signing check**: Flag unpinned actions/deps, persistent shared runners, broad CI tokens, and unsigned artifacts.
- **Flake quarantine auditor**: Enforce flake-rate ceilings, quarantine lanes, owner tracking, and bounded retry limits.
- **Deploy gate validator**: Verify required status checks, protected prod environments, smoke tests, and canary/rollback automation.
- **Markdown sign-off report**: Combine all sections into a clear CI/CD review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_ci_speed` | Audit PR p95 duration, caching, test sharding, parallelism, and path filters. |
| `audit_hermeticity_signing` | Audit pinned deps, ephemeral runners, token scope, and artifact signing. |
| `audit_flake_quarantine` | Audit flake rate, quarantine lane, owner tickets, and retry caps. |
| `audit_deploy_gates` | Verify required checks, protected envs, smoke tests, and rollback readiness. |
| `render_ci_review` | Render a Markdown CI/CD speed & reliability review report. |

## CLI Usage / 命令行用法
```text
python -m src.ci_pipeline_skill --list-tools
python -m src.ci_pipeline_skill --tool audit_ci_speed --args '{"pr_p95_minutes":10,"dep_caching_enabled":true,"test_sharding_enabled":true,"parallel_jobs":true}'
```

## Python API / Python 调用示例
```python
from src.ci_pipeline_skill import handle_tool

res = handle_tool(
    "audit_hermeticity_signing",
    {"deps_pinned": True, "actions_sha_pinned": True, "ephemeral_runners": True, "least_priv_tokens": True, "artifacts_signed": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
