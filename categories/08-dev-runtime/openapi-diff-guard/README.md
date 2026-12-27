# OpenAPI Diff & Contract Guard / OpenAPI 契约校验与破坏性变更卫士

Pure-Python 3.12 stdlib offline OpenAPI 3.x validator, breaking-change diff engine, SemVer classifier, and changelog generator.
纯 Python 3.12 标准库离线 OpenAPI 3.x 规范校验、破坏性变更比对、SemVer 升级判定与变更日志生成插件。

- Homepage: <https://superai.fan/plugins/openapi-diff-guard>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Specification Validator**: Checks OpenAPI version, `info`, path formatting, `{param}` template declarations, duplicate `operationId`, internal `$ref` resolution, and response blocks.
  **规范校验**：检查 OpenAPI 版本、元数据、路径参数一致性、重复 `operationId`、`$ref` 解析与响应定义。
- **Deep Breaking-Change Diff**: Compares v1 vs v2 specs for removed endpoints, newly required parameters/fields, type narrowing, enum shrinkage, numeric/length tightening, and removed status codes.
  **破坏性变更比对**：识别接口删除、必填项新增、类型收窄、枚举缩减与响应状态码移除。
- **SemVer Classification & Changelog**: Automatically recommends `major` / `minor` / `patch` / `none` and emits a structured Markdown changelog.
  **SemVer 分级与日志**：自动给出版本升级建议并输出 Markdown 变更日志。
- **Security Coverage Audit**: Flags mutating endpoints missing security requirements, undefined schemes, and plain HTTP server URLs.
  **安全覆盖审计**：检测缺失鉴权的写接口、未定义安全方案及明文 HTTP 服务地址。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_spec` | Validate an OpenAPI 3.x dict or JSON string offline. |
| `diff_specs` | Diff two OpenAPI 3.x specs and categorize breaking vs non-breaking changes. |
| `classify_semver` | Recommend SemVer bump (`major`/`minor`/`patch`/`none`) with risk summary. |
| `generate_changelog` | Render a Markdown changelog comparing old and new OpenAPI specs. |
| `audit_security_coverage` | Check server schemes and security declarations across operations. |

## CLI Usage / 命令行用法

```bash
python -m src.openapi_diff_guard --list-tools
python -m src.openapi_diff_guard --tool classify_semver --args '{"old_spec": {...}, "new_spec": {...}}'
```

## Python API Example / Python 调用示例

```python
from src.openapi_diff_guard import handle_tool

out = handle_tool("validate_spec", {"spec": {"openapi": "3.0.3", "info": {"title": "Demo", "version": "1.0.0"}, "paths": {}}})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
