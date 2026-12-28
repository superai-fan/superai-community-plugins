# MCP Tool Call Transcript & Contract Assert (`superai-mcp-replay-assert`)

**English** | Pure Python 3.12 stdlib MCP plugin that validates recorded multi-step MCP tool-call transcripts against declared tool JSON Schemas, checks deterministic sequence/state assertions, and diffs two transcripts for regression testing.

**中文** | 纯 Python 3.12 标准库 MCP 插件，对照声明的工具 JSON Schema 校验多步 MCP 工具调用轨迹，运行确定性顺序与状态断言，并支持双轨迹回归对比。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_transcript_contracts` | Validate every call's arguments against tool JSON Schemas / 按工具 Schema 校验轨迹中每次调用的入参 |
| `assert_transcript_expectations` | Run deterministic order, count, error, and field assertions / 运行工具顺序、次数、错误与输出断言 |
| `diff_transcripts` | Compare baseline vs candidate call transcripts for drift / 对比基线与候选轨迹的调用序列与输出漂移 |
| `summarize_transcript` | Compute tool usage histogram, error rate, and latency sum / 汇总轨迹工具调用分布、错误率与耗时 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_replay_assert --list-tools
python -m src.mcp_replay_assert --tool summarize_transcript --args '{"transcript":[{"tool":"search","arguments":{"q":"hi"},"response":{"ok":true},"latency_ms":42}]}'
```
