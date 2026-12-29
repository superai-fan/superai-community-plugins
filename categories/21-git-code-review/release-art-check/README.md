# release-art-check — Release Checksum, Manifest & SBOM Gate / 发版产物校验和清单与元数据完整性门禁

Pure Python 3.12 stdlib MCP plugin that validates release artifact manifests and SBOM metadata for SHA-256 format, version parity, SPDX license tags, duplicate filenames, zero-byte files, and required target-platform coverage.

纯 Python 3.12 标准库实现的 MCP 插件，校验发版产物清单与 SBOM 元数据的 SHA-256 校验和格式、版本号一致性、SPDX 许可证、重名/空文件及目标平台矩阵完整性。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `verify_release_manifest` | Validate artifacts for SHA-256 format, version parity, duplicates, size, and platform matrix | 校验发版产物 SHA-256、版本一致、重名、空包与平台覆盖 |
| `parse_checksums_text` | Parse `SHA256SUMS` style text into verified filename-to-digest records | 解析 `SHA256SUMS` 文本并识别格式错误或重名项 |
| `audit_sbom_licenses` | Check SBOM component entries for missing or disallowed SPDX license identifiers | 审计 SBOM 组件许可证缺失与非白名单 SPDX 风险 |
| `render_release_gate_md` | Render a Markdown release-gate report with go/no-go verdict | 生成包含放行结论与问题清单的 Markdown 发版门禁报告 |

## CLI Usage / 命令行用法

```bash
python -m src.release_art_check --list-tools
python -m src.release_art_check --tool verify_release_manifest --args '{"expected_version":"1.2.0","artifacts":[{"name":"app-1.2.0-linux.tar.gz","version":"1.2.0","platform":"linux-amd64","size_bytes":2048,"sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}]}'
```
