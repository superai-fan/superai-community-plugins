# Plugin License QA / 插件协议文本一致性核查器

Cross-plugin license compatibility and `LICENSE`-text similarity verifier. Pure Python 3.12 standard library, zero network calls.

跨插件开源协议兼容性与 `LICENSE` 文本相似度核查器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Fingerprint actual `LICENSE` text against canonical SPDX profiles (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `BSD-2-Clause`, `ISC`, `MPL-2.0`, `GPL-3.0`).
- Verify manifest declared SPDX IDs against actual `LICENSE` file text and check copyright lines.
- Batch-audit plugin catalogs for SPDX mismatches, missing copyrights, and non-allowlisted licenses.
- Evaluate pairwise license compatibility across permissive and copyleft bundles.
- Render structured Markdown license QA verification reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `detect_spdx_from_text` | Fingerprint `LICENSE` file text to its best-matching SPDX ID. | 将 `LICENSE` 文本指纹匹配至最可能的 SPDX 标识。 |
| `verify_manifest_license` | Confirm declared SPDX matches actual license text and copyright. | 验证声明 SPDX 与实际协议文本及版权行是否一致。 |
| `audit_catalog_licenses` | Batch-audit license consistency across a plugin catalog. | 批量核查插件目录的协议一致性与白名单合规性。 |
| `check_license_compatibility` | Evaluate pairwise compatibility across a set of licenses. | 评估多协议组合间的两两兼容性与冲突。 |
| `render_license_qa_report` | Render a Markdown license QA audit report. | 输出 Markdown 格式的协议核查报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_license_qa --list-tools
python -m src.plugin_license_qa --tool check_license_compatibility --args '{"licenses": ["MIT", "Apache-2.0"]}'
```

## Python API / Python 调用示例

```python
from src.plugin_license_qa import handle_tool

res = handle_tool(
    "detect_spdx_from_text",
    {"license_text": "MIT License\nCopyright (c) 2026 SuperAI\nPermission is hereby granted, free of charge, to any person obtaining a copy..."},
)
print(res["ok"], res["result"]["detected_spdx"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
