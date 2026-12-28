# offline-blob-sync

**Content-Addressed Chunk Sync & Dedup Lab** / **内容寻址分块去重与断点续传规划器**

Pure Python 3.12 stdlib plugin (`superai-offline-blob-sync`, category `远程与移动端`, mode `hybrid`) for building content-addressed SHA-256 chunk manifests (fixed or rolling boundaries), planning resumable delta transfer batches, verifying reassembled blobs, and estimating global deduplication savings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_chunk_manifest` | Split content into fixed or rolling SHA-256 chunks with dedup metrics. | 将内容按定长或滚动边界切分为 SHA-256 分块清单并统计去重率。 |
| `plan_chunk_delta` | Compute missing chunks and resumable transfer batches against existing chunk IDs. | 对比已有分块集合规划缺失差分与可断点续传批次。 |
| `verify_reassembled_blob` | Verify chunk ordering, per-chunk hashes, and final SHA-256 integrity. | 校验分块顺序、单块哈希与重组后总哈希完整性。 |
| `estimate_dedup_savings` | Calculate global dedup factor and shared-chunk hotspots across multiple blobs. | 计算多对象间的全局去重率与热点共享分块。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_blob_sync --list-tools
python -m src.offline_blob_sync --tool build_chunk_manifest --args '{"content": "alpha beta alpha beta", "chunk_size_bytes": 10, "mode": "fixed"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
