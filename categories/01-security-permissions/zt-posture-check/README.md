# Zero-Trust Device Posture Evaluator / 零信任终端态势评估器

Offline endpoint/device zero-trust posture evaluator for conditional-access gating. Scores OS patch lag, disk encryption, hardware MFA binding, firewall state, EDR health, and device certificate age to issue `allow`, `step_up`, or `deny` verdicts. Pure Python 3.12 stdlib, zero network calls.

用于条件访问准入控制的离线终端/设备零信任态势评估器，综合 OS 补丁滞后、磁盘加密、硬件 MFA 绑定、防火墙、EDR 状态与设备证书账龄，输出 `allow`/`step_up`/`deny` 裁决。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Weighted Device Posture Score**: Evaluate normalized 0-100 security posture with per-signal pass/warn/fail diagnostics.
- **Conditional-Access Decisions**: Map device posture + resource sensitivity (`low`/`medium`/`high`/`critical`) into `allow`, `step_up`, or `deny`.
- **Remediation Checklist**: Emit exact self-service steps to bring a non-compliant device back into policy.
- **Fleet Posture Rollup**: Aggregate scores, verdict distributions, and top failing posture signals across a device fleet.
- **Policy Preset Profiles**: Inspect built-in baseline thresholds for standard, elevated, and strict zero-trust tiers.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `score_device_posture` | Compute 0-100 posture score and signal findings / 计算设备零信任态势分与信号明细 |
| `evaluate_access_decision` | Issue allow/step_up/deny conditional-access verdict / 按资源敏感度输出条件访问裁决 |
| `generate_remediation_steps` | Produce user-facing remediation steps for failing checks / 生成终端合规修复步骤 |
| `summarize_fleet_posture` | Roll up fleet compliance and top failing signals / 汇总终端车队合规率与共性缺口 |
| `get_posture_policy` | Return policy threshold preset for a tier / 获取指定安全等级的态势阈值策略 |

## CLI Usage / 命令行用法

```bash
python -m src.zt_posture_check --list-tools
python -m src.zt_posture_check --tool evaluate_access_decision --args '{"device":{"disk_encrypted":true,"firewall_enabled":true,"edr_healthy":true,"mfa_bound":true,"os_patch_lag_days":5,"cert_age_days":20},"resource_tier":"high"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_access_decision",
    {
        "device": {
            "disk_encrypted": True,
            "firewall_enabled": True,
            "edr_healthy": True,
            "mfa_bound": True,
            "os_patch_lag_days": 5,
            "cert_age_days": 20,
        },
        "resource_tier": "critical",
    },
)
print(res["ok"], res["result"]["verdict"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
