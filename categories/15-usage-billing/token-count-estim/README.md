# Token Count Estimator / 离线 Token 估算器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-token-count-estim`
- **Category**: `用量与计费`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/token-count-estim](https://superai.fan/plugins/token-count-estim)

## Overview / 概述

**Token Count Estimator** is a zero-download, pure-Python 3.12 stdlib approximate tokenizer designed for mixed CJK, Latin, code, and JSON payloads. It uses heuristic BPE-style segmentation rules to estimate token counts with category breakdowns, adds chat message-array framing overhead (roles, names, tool calls, tool schemas), and checks whether prompts fit target context windows.

**离线 Token 估算器**基于纯 Python 3.12 标准库实现，无需下载词表文件，面向中英文混合、代码与 JSON 文本提供启发式 BPE 风格 Token 估算，支持聊天消息数组协议开销计算及目标上下文窗口适配检查。

## Features / 核心功能

- Segment-aware heuristic estimator covering CJK ideographs, Latin words, digits, code operators, JSON delimiters, whitespace, and non-BMP symbols/emoji.
- Selectable calibration profiles (`balanced`, `compact_bpe`, `cjk_conservative`, `code_strict`).
- Message-array overhead counter supporting `role`, `content`, `name`, `tool_calls`, and `tools`.
- Multi-window context-fit checker with headroom, utilization percentage, and compaction recommendations.

## MCP / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `estimate_tokens` | Estimate token count and character-class breakdown for plain text, code, or JSON. |
| `count_message_tokens` | Count estimated tokens for a chat message array including framing and tool-schema overhead. |
| `check_context_fit` | Check total prompt + reserved output tokens against one or more context window limits. |

## CLI Usage / 命令行用法

```bash
python src/token_count_estim.py --list-tools
python src/token_count_estim.py --tool estimate_tokens --args '{"text":"你好世界 Hello world {\"ok\": true}"}'
```

## Python API Example / Python 调用示例

```python
from src.token_count_estim import handle_tool

res = handle_tool("check_context_fit", {
    "messages": [{"role": "user", "content": "请总结以下 JSON 数据: {\"a\": 1, \"b\": 2}"}],
    "reserve_output_tokens": 2048,
    "context_window": 8192,
})
print(res["result"]["fits"], res["result"]["headroom_tokens"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
