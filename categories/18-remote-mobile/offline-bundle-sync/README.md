# offline-bundle-sync

**Air-Gapped Delta Bundle Sync Kit / 离线差分同步包与校验套件**

Pure Python 3.12 stdlib plugin for air-gapped and constrained-link synchronization workflows. Builds canonical SHA-256 tree manifests (from either a local directory or virtual entry specs), computes delta sync plans with 3-way conflict detection, verifies bundle checksums with strict traversal protection, and estimates transfer time across media/link profiles.

纯 Python 3.12 标准库插件：面向物理隔离与弱网环境的差分同步套件。支持生成规范化 SHA-256 目录树清单（本地目录或内存虚拟文件列表）、计算差分同步计划并执行三方冲突检测、带路径穿越防护的离线包完整性校验，以及多介质传输耗时估算。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `build_tree_manifest` | Build a deterministic SHA-256 manifest with POSIX relative paths and root Merkle digest. / 生成确定性 SHA-256 目录树清单与全局根摘要。 |
| `compute_delta_plan` | Compute add/update/delete delta actions and optional 3-way conflict classifications. / 计算新增/更新/删除差分计划，并支持基于 base 清单的三方冲突检测。 |
| `verify_bundle_checksums` | Verify manifest canonical integrity, root digest, and file hashes against disk or content map. / 校验清单结构、根摘要以及磁盘目录或内容映射中的文件大小与 SHA-256。 |
| `estimate_transfer_time` | Estimate transfer duration, chunk count, and effective throughput across air-gapped/link profiles. / 估算差分包在各类离线介质或受限链路下的传输耗时、分片数与有效吞吐。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_bundle_sync --list-tools

python -m src.offline_bundle_sync --tool build_tree_manifest --args '{"virtual_files":[{"path":"docs/guide.md","content":"hello offline"}]}'

python -m src.offline_bundle_sync --tool estimate_transfer_time --args '{"total_bytes":52428800,"profile":"satcom_low"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
