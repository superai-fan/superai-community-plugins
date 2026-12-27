# Bundle Release Gate QA / 多插件发布包预审门禁器

Pure-Python 3.12 stdlib pre-publish release gate checking integrity hashes, SPDX license mix, category balance, overlaps, and issuing release certificates.
纯 Python 3.12 标准库离线发布包预审门禁插件，覆盖完整性校验、协议分布、分类均衡、能力重叠检测与发布证书签发。

- Homepage: <https://superai.fan/plugins/bundle-manifest-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Integrity Verification**: Compare expected SHA-256 digests against actual computed hashes across bundle entries.
  **完整性核验**：比对预期与实际 SHA-256 摘要，识别缺失或篡改项。
- **License & Balance Checks**: Enforce allowed SPDX licenses and detect category skew across a release batch.
  **协议与均衡检查**：校验允许的开源协议并识别分类占比失衡。
- **Overlap Detection & Release Certificate**: Surface high tag-overlap pairs and emit a deterministic SHA-256 stamped pass/fail certificate.
  **重叠检测与发布证书**：定位能力重复对并生成可复现的发布门禁证书。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `verify_bundle_hashes` | Verify SHA-256 digests for every entry in a release bundle. |
| `check_license_mix` | Check bundle SPDX licenses against allowed license policy. |
| `check_category_balance` | Measure category counts, shares, and skew warnings. |
| `detect_capability_overlaps` | Flag pairs with high intent-tag Jaccard overlap inside a bundle. |
| `issue_release_certificate` | Emit a deterministic PASS/FAIL release certificate and Markdown summary. |

## CLI Usage / 命令行用法

```bash
python -m src.bundle_manifest_qa --list-tools
python -m src.bundle_manifest_qa --tool check_license_mix --args '{"plugins": [{"id": "a", "license": "MIT"}]}'
```

## Python API Example / Python 调用示例

```python
from src.bundle_manifest_qa import handle_tool

out = handle_tool("check_license_mix", {"plugins": [{"id": "superai-demo", "license": "MIT"}]})
print(out["ok"], out["result"]["compliant"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
