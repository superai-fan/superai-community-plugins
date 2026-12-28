# Prompt Token & Cost Optimizer / 提示词压缩与成本优化器

`superai-prompt-cost-trimmer` is a pure Python stdlib MCP plugin that audits prompt bloat, compacts verbose JSON and tool schemas, and produces lossless or lossy compressed prompts with estimated token and USD cost savings.

`superai-prompt-cost-trimmer` 是一个纯 Python 标准库实现的 MCP 插件，用于检测提示词冗余、精简 JSON 与工具 Schema，并执行无损或有损压缩与成本节省测算。

## Tools / 工具列表

1. **`audit_prompt_bloat`** — Scan a prompt and optional tool schemas for redundant whitespace, exact/near-duplicate instructions, pretty-printed JSON blocks, filler phrases, and oversized schema fields.
   - 扫描提示词与可选工具 Schema，定位冗余空白、重复/近似重复指令、格式化 JSON、口水词及臃肿 Schema 字段。
2. **`compress_prompt`** — Compress a prompt in `lossless` mode (whitespace normalization, JSON minification, exact duplicate removal) or `lossy` mode (adds filler removal, near-duplicate pruning, and optional token-budget clipping).
   - 支持 `lossless` 无损模式与 `lossy` 有损模式压缩，并输出字符、Token 与费用节省指标。
3. **`compact_tool_schemas`** — Minify MCP/function-calling tool schemas by stripping redundant titles/examples, flattening empty descriptions, and optionally truncating long descriptions.
   - 精简 MCP/函数调用工具 Schema，移除冗余标题与示例，并按需裁剪过长描述。
4. **`estimate_prompt_savings`** — Estimate monthly and annual USD savings for a compressed prompt given request volume, token pricing, and prompt cache hit ratio.
   - 结合月调用量、Token 单价与缓存命中率，估算提示词压缩后的月度与年度成本节省。

## CLI Usage / 命令行用法

```bash
python -m src.prompt_cost_trimmer --list-tools

python -m src.prompt_cost_trimmer --tool compress_prompt --args '{"prompt":"Please be sure to always return valid JSON.\n\n\nPlease be sure to always return valid JSON.","mode":"lossless","input_cost_per_1m":3.0}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All text inspection and compression execute locally on caller-supplied strings.
