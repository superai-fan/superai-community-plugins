# Change-Risk & Blast-Radius PR Scorer (`diff-risk-scorer`)

变更风险与爆炸半径 PR 评分器 — Pure Python stdlib MCP plugin calculating pull request risk scores (0–100) from file criticality weights, Shannon scatter entropy across directories, add/delete churn, missing paired tests, and hotspot overlap.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_change_risk` | Compute overall 0–100 risk score, tier (`low`/`medium`/`high`/`critical`), and factor breakdown. | 计算 PR 综合风险分（0–100）、风险等级与因子拆解。 |
| `compute_scatter_entropy` | Measure Shannon entropy of changed lines across directories to quantify change diffusion. | 计算变更行在目录间的香农散落熵，量化跨模块影响广度。 |
| `recommend_mitigations` | Translate risk factors into actionable review/rollout mitigations (canary, feature flag, reviewer count). | 根据风险因子给出评审人数、灰度发布、特性开关等缓释建议。 |
| `render_risk_badge_report` | Output a concise Markdown risk assessment scorecard suitable for PR comments. | 生成适合粘贴到 PR 评论的 Markdown 风险评分卡片。 |

## CLI Usage / 命令行用法

```bash
python -m src.diff_risk_scorer --list-tools
python -m src.diff_risk_scorer --tool score_change_risk --args '{"files":[{"path":"src/auth/jwt.py","added":80,"removed":20}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `math`, `typing`).
- Pure scoring engine over JSON inputs; zero network or subprocess access.
