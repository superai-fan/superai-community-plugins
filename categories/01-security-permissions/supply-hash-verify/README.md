# Supply-Chain Hash & SLSA Verifier / 供应链哈希与 SLSA 溯源校验器

Pure-Python 3.12 stdlib offline release artifact checksum and SLSA-lite provenance verifier.
纯 Python 3.12 标准库离线发布产物哈希清单与 SLSA-lite 溯源校验插件。

- Homepage: <https://superai.fan/plugins/supply-hash-verify>
- License: MIT

## Features / 核心功能

- **Reproducible Checksum Manifests**: Generates canonical sorted `SHA256SUMS` / `SHA512SUMS` text and structured records from artifact payloads with deterministic manifest digest.
  **可复现校验清单**：基于产物内容生成规范排序的 `SHA256SUMS` / `SHA512SUMS` 文本与清单总摘要。
- **Tamper & Drift Detection**: Verifies artifact maps or precomputed digest maps against manifests using constant-time comparison, flagging missing, extra, and tampered entries.
  **篡改与漂移检测**：采用恒定时间比对核验产物摘要，精准识别缺失、新增与被篡改项。
- **SLSA-lite Provenance Verification**: Validates in-toto/SLSA v1 and v0.2 provenance JSON statements for trusted builder ID, source repository, build type, and subject digest match.
  **SLSA-lite 溯源核验**：校验 in-toto/SLSA v1 与 v0.2 声明中的受信任构建器、源码仓库与产物摘要一致性。
- **Release Manifest Diffing**: Compares two release checksum manifests to list added, removed, modified, and unchanged artifacts.
  **发布清单对比**：对比前后两个版本的哈希清单并汇总变更明细。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `hash_artifacts` | Compute SHA-256 and SHA-512 digests for artifact name/content mappings. |
| `generate_checksum_manifest` | Generate sorted `SHA256SUMS`/`SHA512SUMS` manifest text and JSON entries. |
| `verify_checksum_manifest` | Verify artifacts or precomputed digests against a checksum manifest. |
| `verify_slsa_provenance` | Validate SLSA-lite v1/v0.2 provenance statement against policy and expected digests. |
| `diff_manifests` | Diff two checksum manifests for added, removed, and modified artifacts. |

## CLI Usage / 命令行用法

```bash
python -m src.supply_hash_verify --list-tools
python -m src.supply_hash_verify --tool generate_checksum_manifest --args '{"artifacts": {"app.txt": "hello"}}'
```

## Python API Example / Python 调用示例

```python
from src.supply_hash_verify import handle_tool

gen = handle_tool("generate_checksum_manifest", {"artifacts": {"release.tar": "payload"}})
ver = handle_tool("verify_checksum_manifest", {
    "manifest": gen["result"]["manifest_text"],
    "artifacts": {"release.tar": "payload"},
})
print(ver["ok"], ver["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
