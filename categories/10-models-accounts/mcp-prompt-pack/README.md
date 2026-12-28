# MCP Prompt Pack Validator / MCP 提示模板包校验器

Offline MCP `prompts` template library validator and bundle exporter built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 MCP `prompts` 模板库校验与打包导出插件，零网络依赖。

## Features / 核心功能

- Validate MCP prompt pack definitions for unique snake/kebab names, argument declarations, role alternation, and size caps.
- Check placeholder safety: flag undeclared `{{var}}` references, unused declared arguments, and raw nested braces.
- Render individual MCP prompt templates safely without code execution or recursive placeholder expansion.
- Export canonicalized, deterministic JSON bundles with SHA-256 content digests and size rollups.

- 校验 MCP 提示模板包的名称唯一性、参数声明、消息角色交替与体积上限。
- 检查占位符安全性：发现未声明的 `{{var}}` 引用、未使用的声明参数与异常嵌套花括号。
- 无代码执行、无递归展开地安全渲染单条 MCP 提示模板。
- 导出规范化、确定性的 JSON 模板包，附带 SHA-256 摘要与体积汇总。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_prompt_pack` | Validate prompt definitions, arguments, placeholders, roles, and size caps. | 校验模板包的名称、参数、占位符、角色序列与体积上限。 |
| `render_prompt_template` | Safely substitute `{{var}}` placeholders in a prompt template's messages. | 安全替换单条模板消息中的 `{{var}}` 占位符。 |
| `audit_role_alternation` | Audit message sequences for valid MCP roles and alternating turn rules. | 审计消息序列的角色合法性与交替规则合规性。 |
| `export_prompt_bundle` | Export a canonical MCP prompt bundle JSON with deterministic SHA-256 digest. | 导出带确定性 SHA-256 摘要的规范化模板包 JSON。 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_prompt_pack --list-tools
python -m src.mcp_prompt_pack --tool validate_prompt_pack --args '{"prompts": [{"name": "summarize", "arguments": [{"name": "text", "required": true}], "messages": [{"role": "user", "text": "Summarize: {{text}}"}]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pack = {
    "prompts": [
        {
            "name": "review-pr",
            "arguments": [{"name": "diff", "required": True}],
            "messages": [{"role": "user", "text": "Review changes:\n{{diff}}"}],
        }
    ]
}
res = handle_tool("export_prompt_bundle", {"pack_name": "core", "prompts": pack["prompts"]})
assert res["ok"] is True
print(res["result"]["sha256"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
