# OpenSSF-Style Supply-Chain Hygiene Scorer / 供应链安全卫生评分器

Offline OpenSSF-Scorecard-inspired security hygiene scorer for software repositories. Evaluates parsed repository metadata dicts across branch protection, dependency pinning, lockfiles, security policy, SAST, fuzzing, and CI token permissions. Pure Python 3.12 stdlib, zero network calls.

受 OpenSSF Scorecard 启发的离线仓库安全卫生评分器，基于元数据字典评估分支保护、依赖固定、锁文件、安全策略、SAST、模糊测试与 CI 令牌权限。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **0-10 Weighted Scorecard**: Score 12 supply-chain checks with risk weights (`Critical`/`High`/`Medium`/`Low`) and aggregate grade.
- **Check Catalog**: Inspect check weights, scoring rubrics, and remediation guidance by risk tier.
- **Prioritized Roadmap**: Generate phased improvement actions with exact aggregate score-gain estimates.
- **Portfolio Rollup**: Evaluate multiple repositories together to spot org-wide weak checks and bottom-quartile repos.
- **Baseline Diff**: Compare previous and current repository scorecards to detect regressions or track hardening progress.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_checks` | List scorecard checks, weights, and rubrics / 列出评分检查项与权重 |
| `score_repository` | Score a repository metadata dict (0-10 scale) / 对仓库元数据执行 0-10 评分 |
| `generate_roadmap` | Build prioritized remediation plan with score gains / 生成按收益排序的改进路线图 |
| `score_portfolio` | Roll up scores and common gaps across repositories / 汇总多仓库评分与共性短板 |
| `diff_scorecards` | Compare before/after repository metadata scores / 对比前后两次评分变化与回归 |

## CLI Usage / 命令行用法

```bash
python -m src.supply_chain_score --list-tools
python -m src.supply_chain_score --tool score_repository --args '{"repo":"demo-api","metadata":{"branch_protected":true,"required_reviews":2,"pinned_actions_ratio":1.0}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "score_repository",
    {
        "repo": "example-service",
        "metadata": {
            "branch_protected": True,
            "required_reviews": 2,
            "pinned_actions_ratio": 1.0,
            "lockfile_present": True,
            "security_policy": True,
        },
    },
)
print(res["ok"], res["result"]["weighted_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
