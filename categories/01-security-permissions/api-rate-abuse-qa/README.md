# API Abuse & Enumeration Policy Analyzer / API 滥用与枚举防护分析器

Offline analyzer for API abuse, credential-stuffing, and object/account enumeration defenses. Audits endpoint rate-limit rules, lockout jitter, burst thresholds, and replays synthetic request traces to flag suspicious patterns. Pure Python 3.12 stdlib, zero network calls.

离线 API 滥用、撞库与枚举防护分析器：审计端点限速规则、账户锁定抖动与突发阈值，并回放合成请求轨迹以识别枚举、撞库与异常轮询行为。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Endpoint Rule Audit**: Evaluate auth, OTP, password-reset, and data-export endpoints for missing limits, weak lockout, missing jitter, or overly permissive bursts.
- **Credential-Stuffing Detection**: Analyze synthetic login traces for high unique-username failure ratios per client or rapid distributed failures per account.
- **Enumeration Detection**: Spot sequential object-ID probing and high 404/403 ratios across distinct resource paths.
- **Lockout Jitter Simulation**: Model exponential backoff with jitter vs. fixed lockout windows to prevent predictable retry storms.
- **Hardened Policy Preset**: Generate recommended defensive rate-limit configs per endpoint sensitivity class.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_endpoint_rules` | Audit API endpoint rate-limit and lockout rules / 审计 API 接口限速与锁定策略 |
| `detect_credential_stuffing` | Detect stuffing patterns in synthetic login traces / 检测合成登录轨迹中的撞库模式 |
| `detect_enumeration` | Detect ID/resource enumeration via 403/404 patterns / 检测接口资源枚举与顺序探测 |
| `simulate_lockout_backoff` | Model exponential lockout schedules with jitter / 模拟带抖动的指数退避锁定策略 |
| `recommend_endpoint_policy` | Return baseline hardened rules for an endpoint class / 生成接口敏感度对应的加固模板 |

## CLI Usage / 命令行用法

```bash
python -m src.api_rate_abuse_qa --list-tools
python -m src.api_rate_abuse_qa --tool recommend_endpoint_policy --args '{"endpoint_class":"auth"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_endpoint_rules",
    {
        "endpoints": [
            {"path": "/api/login", "class": "auth", "rpm": 120, "burst": 60, "lockout_after": 20, "jitter": False}
        ]
    },
)
print(res["ok"], res["result"]["compliant"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
