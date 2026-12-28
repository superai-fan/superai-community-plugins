# Plugin Mirror Sync Planner / 多区插件镜像同步规划器

Pure-Python 3.12 stdlib offline multi-region plugin registry mirror differ, transfer estimator, digest validator, wave planner, and rollback pointer builder.
纯 Python 3.12 标准库离线多区插件镜像同步规划插件，支持主备清单差异、增量传输估算、摘要校验、分层波次与回滚指针生成。

- Homepage: <https://superai.fan/plugins/plugin-mirror-plan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Primary vs Mirror Diff**: Classify packages into `to_upload`, `to_update`, `to_remove`, `digest_mismatch`, and `in_sync`.
  **主备差异比对**：精确区分新增上传、版本更新、清理下架与摘要不一致项。
- **Delta Transfer Estimation**: Calculate delta bytes, ETA under target Mbps bandwidth, and skipped in-sync savings.
  **增量传输估算**：计算增量字节、预计耗时与去重节省比例。
- **Digest Integrity Check**: Verify SHA-256 format and detect digest mismatches or missing checksums.
  **摘要完整性核验**：校验 SHA-256 格式及主备摘要一致性。
- **Staged Waves & Rollback Pointers**: Generate canary-first sync waves and deterministic rollback checkpoints.
  **波次编排与回滚指针**：生成灰度优先同步波次与可追溯回滚检查点。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_primary_vs_mirror` | Compare primary and mirror manifests for sync actions and digest mismatches. |
| `estimate_delta_transfer` | Estimate delta transfer bytes, ETA seconds, and bandwidth savings. |
| `validate_mirror_digests` | Validate SHA-256 digests and detect mismatches across primary and mirror. |
| `plan_sync_waves` | Group target regions into staged canary-first sync waves. |
| `build_rollback_pointers` | Build deterministic rollback checkpoint pointers for modified mirror entries. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_mirror_plan --list-tools
python -m src.plugin_mirror_plan --tool plan_sync_waves --args '{"regions": ["canary-east", "ap-south", "eu-west", "us-west"], "canary_region": "canary-east", "max_parallel": 2}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_mirror_plan import handle_tool

primary = [{"id": "a", "version": "1.1.0", "sha256": "a" * 64, "size_bytes": 4096}]
mirror = [{"id": "a", "version": "1.0.0", "sha256": "b" * 64, "size_bytes": 3800}]
out = handle_tool("diff_primary_vs_mirror", {"primary": primary, "mirror": mirror})
print(out["ok"], out["result"]["to_update"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
