# Memory Sync Pack (`superai-memory-sync-pack`)

Pure-Python 3.12 stdlib cross-device memory bundle exporter/importer with **SHA-256 integrity manifests** and **deterministic 3-way merge**.

纯 Python 3.12 标准库实现的跨设备记忆打包与同步工具，提供 **SHA-256 完整性校验清单** 与 **确定性三方合并（base / local / remote）**。

## Features / 核心特性

- **Canonical SHA-256 Manifest / 规范化完整性清单**: Computes deterministic per-item and bundle-level SHA-256 digests so tampering or truncation is caught immediately.
- **File or In-Memory Mode / 文件或内存模式**: Export/import bundles directly as JSON dicts or `.json` files.
- **Deterministic 3-Way Merge / 确定性三方合并**: Handles adds, updates, deletes, and concurrent edits across `base`, `local`, and `remote` bundles with conflict strategies (`lww`, `prefer_local`, `prefer_remote`, `manual`).

## Tool Specs (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `sync_export_bundle` | Build a memory sync bundle with SHA-256 manifest and optionally save to `output_path`. |
| `sync_verify_import` | Verify a bundle's SHA-256 manifest (from dict or `bundle_path`) and return validated items. |
| `sync_merge_three_way` | Deterministically merge `base`, `local`, and `remote` bundles and output a fresh verified bundle plus conflict report. |

## CLI Usage / 命令行用法

```bash
python src/memory_sync_pack.py --list-tools
python src/memory_sync_pack.py --tool sync_export_bundle --args '{"device_id": "laptop", "items": [{"id": "m1", "content": "Hello", "updated_at": 100}]}'
```

## Python API Example

```python
from memory_sync_pack import handle_tool

bundle = handle_tool("sync_export_bundle", {"device_id": "node-a", "items": [{"id": "m1", "content": "Note", "updated_at": 10}]})["result"]["bundle"]
check = handle_tool("sync_verify_import", {"bundle": bundle})
assert check["result"]["valid"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/memory-sync-pack
- Repository: https://github.com/superai-fan
- License: MIT
