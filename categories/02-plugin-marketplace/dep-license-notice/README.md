# Dependency License & Notice Builder / 多插件许可证与声明聚合器

Pure-Python 3.12 stdlib SPDX license classifier, compliance auditor, matrix builder, and `THIRD_PARTY_NOTICES.md` generator.
纯 Python 3.12 标准库离线多插件许可证合规插件，支持 SPDX 协议分级、合规风险检测、归属矩阵与第三方声明文档自动生成。

- Homepage: <https://superai.fan/plugins/dep-license-notice>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **SPDX Classification**: Classify permissive, weak-copyleft, strong-copyleft, and proprietary SPDX identifiers with obligation notes.
  **SPDX 分级**：识别宽松、弱传染、强传染及专有协议并附义务说明。
- **Compliance Auditing**: Flag missing licenses, unknown SPDX IDs, and copyleft exposure against project distribution policy.
  **合规审查**：按发布策略检测缺失声明、未知协议及传染性风险。
- **Notices Aggregation**: Generate clean `THIRD_PARTY_NOTICES.md` documents grouping packages by license and verifying completeness.
  **声明聚合与核验**：生成结构化第三方声明文档并验证覆盖完整性。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_spdx_license` | Classify an SPDX license identifier into risk category and obligations. |
| `audit_license_compliance` | Audit plugin/dependency licenses against copyleft and unknown-ID policies. |
| `build_spdx_matrix` | Build an SPDX distribution matrix grouped by category and identifier. |
| `generate_third_party_notices` | Generate a clean `THIRD_PARTY_NOTICES.md` Markdown document. |
| `check_notice_completeness` | Check that an existing notices Markdown covers every declared component. |

## CLI Usage / 命令行用法

```bash
python -m src.dep_license_notice --list-tools
python -m src.dep_license_notice --tool classify_spdx_license --args '{"spdx": "Apache-2.0"}'
```

## Python API Example / Python 调用示例

```python
from src.dep_license_notice import handle_tool

out = handle_tool("generate_third_party_notices", {
    "components": [{"name": "demo-tool", "version": "1.0.0", "license": "MIT", "author": "SuperAI Community"}]
})
print(out["ok"], "MIT" in out["result"]["markdown"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
