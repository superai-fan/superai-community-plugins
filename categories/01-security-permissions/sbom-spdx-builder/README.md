# Offline SBOM & SPDX Builder / 离线 SBOM 与 SPDX 构建器

Pure-Python 3.12 stdlib offline SBOM generator, license compliance auditor, and diff analyzer.
纯 Python 3.12 标准库离线 SBOM 构建器，支持 SPDX 2.3 / CycloneDX-lite 输出、许可证合规审计与差异对比。

- Homepage: <https://superai.fan/plugins/sbom-spdx-builder>
- License: MIT

## Features / 核心功能

- **Multi-Ecosystem Manifest Parsing**: Offline parsing of `requirements.txt`, `pyproject.toml`, `package.json`, and `Cargo.toml` with zero network access.
  **多生态清单解析**：离线解析 Python、Node.js 与 Rust 依赖清单，零网络请求。
- **SPDX 2.3 & CycloneDX-lite Output**: Emits structured documents with deterministic SHA-256 digests, canonical PURLs, and dependency relationships.
  **双格式 SBOM 输出**：生成含确定性 SHA-256 摘要、规范化 PURL 与依赖关系图的 SPDX 2.3 / CycloneDX-lite 文档。
- **License Compliance Gate**: Classifies permissive, weak copyleft, strong copyleft, proprietary, and unknown licenses against configurable allow/deny policy gates.
  **许可证合规门禁**：区分宽松、弱传染、强传染、专有与未知许可证，支持可配置允许/拒绝策略。
- **SBOM Diffing**: Detects added, removed, upgraded, downgraded packages and license drift between two snapshots.
  **SBOM 差异分析**：精准识别新增、移除、升级、降级依赖与许可证漂移。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_sbom` | Build SPDX 2.3 or CycloneDX-lite SBOM from manifest files. |
| `audit_licenses` | Run license taxonomy and policy gate checks on manifests or components. |
| `diff_sboms` | Compare two SBOM snapshots for package changes and license drift. |
| `build_component_graph` | Produce dependency graph nodes, edges, and ecosystem statistics. |
| `compute_purl_and_hashes` | Generate canonical PURLs and SHA-256/SHA-512 integrity digests. |

## CLI Usage / 命令行用法

```bash
python -m src.sbom_spdx_builder --list-tools
python -m src.sbom_spdx_builder --tool compute_purl_and_hashes --args '{"components": [{"ecosystem": "pypi", "name": "Flask", "version": "3.0.3"}]}'
```

## Python API Example / Python 调用示例

```python
from src.sbom_spdx_builder import handle_tool

out = handle_tool("generate_sbom", {
    "manifests": {"requirements.txt": "flask==3.0.3\nclick==8.1.7\n"},
    "format": "spdx",
    "project_name": "demo-app",
})
print(out["ok"], out["result"]["spdxVersion"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
