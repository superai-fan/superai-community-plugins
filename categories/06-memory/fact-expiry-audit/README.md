# Fact Expiry Audit / 易变记忆事实保鲜度审计器

Pure-Python 3.12 stdlib volatile memory fact freshness, TTL, and renewal-queue auditor.
纯 Python 3.12 标准库离线易变记忆事实保鲜度与 TTL 审计插件。

- Homepage: <https://superai.fan/plugins/fact-expiry-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Volatility Classification**: Automatically classifies memory facts into `ephemeral`, `versioned`, `policy`, or `stable` classes with default TTL windows.
  **易变性分类**：自动识别临时、版本化、策略与稳定四类事实并匹配默认保鲜期。
- **Expiry & Staleness Auditing**: Evaluates fact age against class/explicit TTLs, flagging `expired`, `expiring_soon`, and `fresh` records.
  **过期与临期检查**：对比事实年龄与有效期，划分已过期、即将过期与新鲜状态。
- **Prioritized Renewal Queue**: Ranks expired/expiring facts by urgency, importance, and dependency count so owners review critical facts first.
  **续期复核队列**：综合紧迫度、重要性与引用数生成优先复核清单。
- **Freshness Scorecard & Forecast**: Computes overall freshness score (0-100) and forecasts upcoming expirations over the next N days.
  **保鲜度评分与到期预测**：输出整体健康分并预测未来 N 天内到期数量。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_volatility` | Classify memory facts into `ephemeral`, `versioned`, `policy`, or `stable`. |
| `audit_freshness` | Audit facts against TTLs and compute overall freshness score and status breakdown. |
| `build_renewal_queue` | Build a budget-capped prioritized renewal queue for expired/expiring facts. |
| `forecast_expiries` | Forecast how many facts will expire in upcoming day buckets over N days. |
| `apply_renewals` | Mark selected fact IDs as renewed at `as_of` and recompute next expiry dates. |

## CLI Usage / 命令行用法

```bash
python -m src.fact_expiry_audit --list-tools
python -m src.fact_expiry_audit --tool classify_volatility --args '{"facts": [{"id": "f1", "text": "Current release is v2.3.0"}, {"id": "f2", "text": "Today meeting starts at 3pm"}]}'
```

## Python API Example / Python 调用示例

```python
from src.fact_expiry_audit import handle_tool

facts = [
    {"id": "f1", "text": "Today status is degraded", "updated_at": "2026-12-01"},
    {"id": "f2", "text": "Python uses indentation for blocks", "updated_at": "2026-06-01"},
]
out = handle_tool("audit_freshness", {"facts": facts, "as_of": "2026-12-26"})
print(out["ok"], out["result"]["freshness_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
