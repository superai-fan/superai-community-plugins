# SPDX License Header & Notice Auditor (`license-header-chk`)

开源协议头与合规声明审计器 — Pure Python stdlib MCP plugin for checking and inserting SPDX license headers across multiple programming languages, auditing mixed/incompatible license combinations, and generating `THIRD_PARTY_NOTICES.md`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_spdx_headers` | Scan source files for missing, malformed, or mismatched SPDX license headers. | 扫描多语言源码文件，检测缺失、格式错误或不一致的 SPDX 协议头。 |
| `insert_spdx_headers` | Insert or update SPDX license headers preserving shebangs and Python encoding cookies. | 在保留 shebang 与编码声明的前提下安全插入或更新 SPDX 协议头。 |
| `check_license_compatibility` | Evaluate compatibility of project and dependency SPDX identifiers against a target license. | 评估项目与依赖的 SPDX 许可证组合与目标协议的兼容性风险。 |
| `generate_third_party_notices` | Render a structured `THIRD_PARTY_NOTICES.md` document grouped by license identifier. | 按许可证分类生成结构化的 `THIRD_PARTY_NOTICES.md` 声明文档。 |

## CLI Usage / 命令行用法

```bash
python -m src.license_header_chk --list-tools
python -m src.license_header_chk --tool audit_spdx_headers --args '{"files":[{"path":"app.py","content":"print(1)\n"}],"expected_spdx":"MIT"}'
python -m src.license_header_chk --tool check_license_compatibility --args '{"project_license":"MIT","dependency_licenses":["Apache-2.0","GPL-3.0-only"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Zero filesystem writes, zero network calls, zero subprocess execution.
