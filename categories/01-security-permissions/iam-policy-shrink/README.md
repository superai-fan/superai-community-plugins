# IAM Policy Least-Privilege Reducer / IAM 权限最小化收敛器

Pure-Python 3.12 stdlib offline cloud IAM policy least-privilege reducer and privilege-escalation auditor.
纯 Python 3.12 标准库离线云 IAM 策略最小权限收敛与提权风险识别插件。

- Homepage: <https://superai.fan/plugins/iam-policy-shrink>
- License: MIT

## Features / 核心功能

- **Granted-vs-Used Reconciliation**: Compares IAM `Allow` statements against observed usage events (`action`, `resource`) to isolate unused grants and wildcard over-provisioning.
  **授权与实耗对账**：比对 IAM 授权声明与实际调用日志，定位未使用权限与通配符冗余。
- **Privilege-Escalation Action Detection**: Flags known escalation vectors (`iam:PassRole`, `iam:CreatePolicyVersion`, `iam:AttachRolePolicy`, `sts:AssumeRole` on `*`, `lambda:UpdateFunctionCode`, `NotAction`).
  **提权动作识别**：识别高危提权路径与 `NotAction` 隐式放行风险。
- **Policy Shrinking & Merging**: Synthesizes clean least-privilege IAM JSON containing only observed `(action, resource)` pairs while preserving explicit `Deny` statements.
  **自动收敛与合并**：保留显式 `Deny` 声明，仅基于实际使用记录生成精简 `Allow` 策略并合并重复语句。
- **Reduction Scorecard**: Reports removed actions, wildcard elimination count, and percentage attack-surface reduction.
  **收敛效果评分**：量化动作削减率、通配符消除数与风险分下降幅度。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `shrink_iam_policy` | Generate a least-privilege IAM policy from granted policy + usage events. |
| `diff_granted_vs_used` | Diff granted IAM actions/resources against actually used events. |
| `flag_escalation_actions` | Detect privilege-escalation actions, wildcards, and NotAction risks. |
| `score_policy_reduction` | Compare original vs shrunk IAM policy risk and surface reduction. |
| `merge_allow_statements` | Deduplicate and merge Allow statements sharing identical resource sets. |

## CLI Usage / 命令行用法

```bash
python -m src.iam_policy_shrink --list-tools
python -m src.iam_policy_shrink --tool flag_escalation_actions --args '{"policy": {"Statement": [{"Effect": "Allow", "Action": ["iam:PassRole"], "Resource": "*"}]}}'
```

## Python API Example / Python 调用示例

```python
from src.iam_policy_shrink import handle_tool

out = handle_tool("shrink_iam_policy", {
    "policy": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:*"], "Resource": "*"}]},
    "usage_events": [{"action": "s3:GetObject", "resource": "arn:example:s3:::docs/a.txt"}],
})
print(out["ok"], out["result"]["shrunk_policy"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
