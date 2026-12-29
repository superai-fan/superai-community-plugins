# Web Storage Quota & Hygiene Auditor / 浏览器存储配额与卫生审计器

Pure-Python 3.12 stdlib auditor for client-side Web Storage quota budgets, key hygiene, and cleanup planning.
纯 Python 3.12 标准库浏览器客户端存储配额预算、键名卫生与清理规划插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **UTF-16 Quota Accounting**: Calculates exact browser UTF-16 byte consumption per key/value pair against standard `localStorage` (5 MiB) and custom IndexedDB/Cache API budgets.
  **UTF-16 配额估算**：按浏览器存储编码规则精确计算键值对 UTF-16 字节占用与配额利用率。
- **Key Security & Hygiene Audit**: Flags sensitive credential-like or PII-like key names, missing namespace/version prefixes, and large serialized JSON blobs.
  **键名安全与卫生检查**：识别疑似敏感凭据或个人信息的键名、缺失命名空间/版本前缀以及超大 JSON 项。
- **TTL & Eviction Planning**: Identifies expired or unbounded cache entries and produces prioritized cleanup plans to reclaim storage quota.
  **TTL 与清理规划**：检测过期或无 TTL 缓存条目，输出按可回收空间排序的清理方案。
- **Namespace Breakdown**: Groups storage usage by prefix to surface runaway feature caches.
  **命名空间统计**：按前缀聚合字节占用与条目数，快速定位膨胀模块。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_storage_quota` | Compute UTF-16 byte usage, largest entries, and quota utilization %. |
| `audit_storage_keys` | Audit keys for sensitive names, PII cues, missing namespace/version, and oversized values. |
| `group_by_namespace` | Aggregate storage entry counts and UTF-16 bytes by key prefix. |
| `plan_storage_cleanup` | Identify expired/stale/oversized entries to reach a target quota utilization %. |
| `check_storage_policy` | Combine quota, security, and namespace checks into a 0-100 score and grade. |

## CLI Usage / 命令行用法

```bash
python -m src.web_storage_audit --list-tools
python -m src.web_storage_audit --tool estimate_storage_quota --args '{"entries": {"app:v1:theme": "dark"}}'
```

## Python API Example / Python 调用示例

```python
from src.web_storage_audit import handle_tool

out = handle_tool("audit_storage_keys", {"entries": {"app:v1:prefs": "{\"lang\":\"en\"}"}})
print(out["ok"], out["result"]["finding_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
