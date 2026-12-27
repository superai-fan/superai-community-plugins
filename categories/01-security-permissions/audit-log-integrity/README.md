# Audit Log Hash-Chain & Merkle Verifier / 审计日志哈希链与默克尔校验器

Pure-Python 3.12 stdlib tamper-evident SHA-256 hash-chain and Merkle audit-log builder and verifier.
纯 Python 3.12 标准库防篡改 SHA-256 哈希链与默克尔树审计日志构建及校验插件。

- Homepage: <https://superai.fan/plugins/audit-log-integrity>
- License: MIT

## Features / 核心功能

- **Canonical Hash-Chain Logging**: Appends structured events linked by `prev_hash`, sequence numbers, and SHA-256 entry hashes with deterministic checkpoint roots.
  **规范哈希链日志**：通过 `prev_hash`、递增序号与 SHA-256 摘要串联结构化事件并输出检查点根哈希。
- **Tamper / Reorder / Deletion Localization**: Verifies chain continuity from genesis to head and reports exact indices of altered payloads, broken links, or sequence gaps.
  **篡改/重排/删除定位**：从创世哈希逐条校验连续性，精准定位篡改、断链与跳号记录。
- **Merkle Inclusion Proofs**: Builds binary SHA-256 Merkle trees with domain-separated leaf/internal prefixes and independently verifies inclusion proofs.
  **默克尔包含性证明**：基于域分离前缀构建二叉 SHA-256 默克尔树并支持独立验证路径证明。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_hash_chain` | Build a SHA-256 hash-chained log and checkpoint from raw event dicts. |
| `append_event` | Append a single event to an existing hash chain and update checkpoint metadata. |
| `verify_hash_chain` | Verify chain integrity, sequence continuity, and optional expected head hash. |
| `build_merkle_proof` | Compute Merkle root and inclusion proof for a given entry index. |
| `verify_merkle_proof` | Verify a Merkle inclusion proof against an expected root hash. |

## CLI Usage / 命令行用法

```bash
python -m src.audit_log_integrity --list-tools
python -m src.audit_log_integrity --tool build_hash_chain --args '{"events": [{"action": "login", "actor": "alice"}]}'
```

## Python API Example / Python 调用示例

```python
from src.audit_log_integrity import handle_tool

built = handle_tool("build_hash_chain", {"events": [{"action": "create"}, {"action": "approve"}]})
check = handle_tool("verify_hash_chain", {"entries": built["result"]["entries"]})
print(check["ok"], check["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
