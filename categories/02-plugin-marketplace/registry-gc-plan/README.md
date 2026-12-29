# Registry Artifact GC Planner / 注册表产物垃圾回收规划器

Pure-Python 3.12 stdlib offline retention planner, orphan-blob detector, space-reclamation estimator, and deletion safety-guard checker.
纯 Python 3.12 标准库离线注册表垃圾回收规划插件，支持保留策略筛选、孤立块识别、回收空间测算与删除安全护栏验证。

- Homepage: <https://superai.fan/plugins/registry-gc-plan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Retention Policy Planning**: Keep the latest `N` releases per plugin, honor protected channels/versions, and enforce minimum age windows before flagging deletions.
  **保留策略规划**：支持每插件保留最新 N 版、受保护渠道/版本豁免及最小保留天数。
- **Orphan Blob Detection**: Cross-check stored content-addressed blobs against active manifest digests to surface unreferenced blobs.
  **孤立块识别**：比对存储摘要与活跃清单引用，精确定位未引用孤立对象。
- **Space & Safety Guards**: Estimate reclaimed bytes and verify hard safety invariants (never delete latest, never exceed max delete ratio, never break pinned consumers).
  **空间估算与安全护栏**：测算回收字节并强制校验最新/锁定/比例上限护栏。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `plan_artifact_gc` | Apply keep-last-N, age, and protected-channel retention rules to artifacts. |
| `detect_orphan_blobs` | Find stored blobs not referenced by any active manifest digest. |
| `estimate_reclaimed_bytes` | Compute retained vs reclaimable bytes and per-plugin savings ranking. |
| `verify_gc_safety_guards` | Validate a candidate deletion list against hard safety invariants. |
| `render_gc_plan_report` | Render a dry-run Markdown garbage-collection plan and safety summary. |

## CLI Usage / 命令行用法

```bash
python -m src.registry_gc_plan --list-tools
python -m src.registry_gc_plan --tool detect_orphan_blobs --args '{"stored_blobs": [{"digest": "aaa", "size_bytes": 100}, {"digest": "bbb", "size_bytes": 250}], "referenced_digests": ["aaa"]}'
```

## Python API Example / Python 调用示例

```python
from src.registry_gc_plan import handle_tool

out = handle_tool("detect_orphan_blobs", {
    "stored_blobs": [{"digest": "d1", "size_bytes": 500}, {"digest": "d2", "size_bytes": 1200}],
    "referenced_digests": ["d1"],
})
print(out["ok"], out["result"]["orphan_bytes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
