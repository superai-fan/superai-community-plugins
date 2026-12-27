# Plugin ABI Compatibility Checker / 插件契约 ABI 兼容性检查器

Pure-Python 3.12 stdlib `TOOL_SPEC` ABI differ, return-envelope contract verifier, stability auditor, and SemVer impact estimator.
纯 Python 3.12 标准库离线插件契约兼容性检查插件，支持新旧 `TOOL_SPEC` 差异比对、返回信封校验与 SemVer 版本影响评估。

- Homepage: <https://superai.fan/plugins/plugin-abi-checker>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **TOOL_SPEC ABI Diff**: Catch removed tools, newly required parameters, removed properties, type narrowing, and enum shrinkage between v1 and v2.
  **契约 ABI 差异**：识别移除工具、新增必填、删除字段、类型收紧与枚举缩减。
- **Envelope Contract Check**: Validate success (`ok`, `plugin_id`, `tool`, `result`) and error (`ok: false`, `error`) response envelopes.
  **返回信封校验**：核对成功与失败响应信封字段规范。
- **SemVer Impact & Stability Audit**: Derive `major` / `minor` / `patch` / `none` bump guidance and flag untyped parameters.
  **版本影响与稳定性审计**：推导语义化版本升级级别并标记弱类型定义。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_tool_spec_abi` | Compare v1 and v2 `TOOL_SPEC` lists for breaking and non-breaking ABI changes. |
| `check_envelope_contract` | Validate sample handler response envelopes against the SuperAI contract. |
| `compute_semver_impact` | Map v1->v2 `TOOL_SPEC` diff findings to a recommended SemVer bump. |
| `audit_abi_stability` | Flag stability anti-patterns in a single `TOOL_SPEC` list. |
| `render_abi_report` | Render a Markdown ABI compatibility and SemVer recommendation report. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_abi_checker --list-tools
python -m src.plugin_abi_checker --tool compute_semver_impact --args '{"old_spec": [{"name": "ping", "inputSchema": {"type": "object", "properties": {}}}], "new_spec": [{"name": "ping", "inputSchema": {"type": "object", "properties": {"v": {"type": "string"}}}}]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_abi_checker import handle_tool, TOOL_SPEC

out = handle_tool("audit_abi_stability", {"tool_spec": TOOL_SPEC})
print(out["ok"], out["result"]["stable"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
