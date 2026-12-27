# Catalog Mirror QA / 注册表镜像一致性校验器

Multi-region registry mirror consistency verifier. Pure Python 3.12 standard library, zero network calls.

多区插件注册表镜像一致性校验器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Compare primary artifact digests against every mirror region to detect missing, mismatched, and extra artifacts.
- Audit mirror replication lag seconds against warning and stale SLA thresholds.
- Evaluate combined digest integrity and lag freshness to determine failover-eligible regions and quorum readiness.
- Generate prioritized resync/repair manifests estimating transfer bytes to heal drift.
- Render structured Markdown mirror QA and failover-readiness reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compare_mirror_digests` | Compare primary vs mirror artifact digest maps. | 比对主站与各镜像区的制品摘要映射。 |
| `audit_mirror_lag` | Classify mirror regions by replication lag SLA. | 按复制延迟阈值分级评估镜像新鲜度。 |
| `check_failover_readiness` | Determine failover-eligible mirrors and quorum status. | 评估可承接容灾切换的镜像与法定人数状态。 |
| `plan_resync_batch` | Build a prioritized repair list for drifted/missing artifacts. | 生成含传输量估算的优先重同步修复清单。 |
| `render_mirror_qa_report` | Render a Markdown multi-region mirror QA summary. | 输出 Markdown 格式的多区镜像一致性报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_mirror_qa --list-tools
python -m src.catalog_mirror_qa --tool audit_mirror_lag --args '{"mirrors": [{"region": "eu-west", "lag_seconds": 12}]}'
```

## Python API / Python 调用示例

```python
from src.catalog_mirror_qa import handle_tool

res = handle_tool(
    "compare_mirror_digests",
    {
        "primary": {"alpha@1.0.0": {"sha256": "aaa", "bytes": 1024}},
        "mirrors": [{"region": "eu-west", "artifacts": {"alpha@1.0.0": {"sha256": "aaa", "bytes": 1024}}}],
    },
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
