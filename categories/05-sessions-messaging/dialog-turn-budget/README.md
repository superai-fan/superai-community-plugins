# Dialog Turn Budget / 对话轮次预算裁剪器

Pure-Python 3.12 stdlib conversation token estimator, tool-pair invariant validator, and multi-strategy context trimmer.
纯 Python 3.12 标准库对话 Token 估算、工具配对校验与多策略上下文裁剪插件。

- Homepage: <https://superai.fan/plugins/dialog-turn-budget>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Token Estimation**: Separately models CJK ideographs/kana/hangul and Latin/numeric text with per-message role, name, and tool payload overhead.
  **双语 Token 估算**：分别计算 CJK 字符与拉丁/数字文本的 Token 消耗，并计入角色、名称与工具调用结构开销。
- **Tool-Pair Invariant Verification**: Detects orphan tool calls, orphan tool results, duplicate call IDs, and out-of-order responses.
  **工具配对校验**：检测孤立的 `tool_calls` 或 `tool` 返回消息、重复 ID 与乱序响应。
- **Four Truncation Strategies**: Supports `sliding_window`, `keep_pinned_head`, `priority_score`, and `tool_pair_safe` while preserving system turns.
  **四种裁剪策略**：支持滑动窗口、保留固定头部、优先级打分与工具配对安全裁剪，并默认保留系统消息。
- **Compaction Telemetry**: Reports tokens before/after, savings ratio, dropped turns, and strategy comparisons.
  **压缩遥测对比**：输出裁剪前后 Token 数、节省比例、丢弃轮次与多策略对比推荐。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_tokens` | Estimate bilingual token counts and per-turn breakdown with role/tool overhead. |
| `validate_tool_pairs` | Verify assistant `tool_calls` and `tool` result pairing invariants. |
| `plan_turn_budget` | Simulate trimming without mutating input and return budget plan telemetry. |
| `trim_conversation` | Apply a truncation strategy and return trimmed messages plus telemetry. |
| `compare_strategies` | Compare all four truncation strategies side-by-side for a target budget. |

## CLI Usage / 命令行用法

```bash
python -m src.dialog_turn_budget --list-tools
python -m src.dialog_turn_budget --tool estimate_tokens --args '{"messages": [{"role": "user", "content": "Hello 你好世界"}]}'
```

## Python API Example / Python 调用示例

```python
from src.dialog_turn_budget import handle_tool

out = handle_tool(
    "trim_conversation",
    {
        "messages": [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "First question"},
            {"role": "assistant", "content": "First answer"},
            {"role": "user", "content": "Latest question"},
        ],
        "max_tokens": 45,
        "strategy": "tool_pair_safe",
    },
)
print(out["ok"], out["result"]["telemetry"]["tokens_after"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
