# Multi-Turn Chat Quadratic Token Cost Model / 多轮长对话二次方 Token 成本建模器

`superai-llm-context-cost` is a pure Python stdlib MCP plugin for modeling cumulative quadratic input-token growth in multi-turn conversations and comparing `full_history`, `sliding_window`, `summary_compaction`, and `prefix_cached` strategies.

`superai-llm-context-cost` 是一个纯 Python 标准库实现的 MCP 插件，用于建模多轮对话输入 Token 二次方膨胀成本，并横向对比全量历史、滑动窗口、摘要压缩与前缀缓存策略。

## Tools / 工具列表

1. **`simulate_conversation_cost`** — Replay N conversation turns under a single strategy (`full_history`, `sliding_window`, `summary_compaction`, or `prefix_cached`), returning per-turn tokens and cumulative USD.
   - 按指定策略推演 N 轮对话的逐轮 Token 与累计成本。
2. **`compare_history_strategies`** — Benchmark all four context-management strategies side-by-side on the same conversation length, showing savings % vs. full history.
   - 对同一对话规模横向对比四种历史管理策略及相对全量历史的节省比例。
3. **`find_compaction_trigger`** — Sweep summary compaction intervals (`every K turns`) to pick the lowest-cost trigger accounting for summarizer LLM call overhead.
   - 扫描摘要压缩触发周期，在计入摘要调用成本的前提下求出最省费触发间隔。
4. **`estimate_monthly_chat_budget`** — Scale single-conversation modeled cost across monthly active sessions and turns-per-session distributions.
   - 将单会话成本放大至月活跃会话规模并输出月/年预算预测。

## CLI Usage / 命令行用法

```bash
python -m src.llm_context_cost --list-tools

python -m src.llm_context_cost --tool compare_history_strategies --args '{"turns":25,"system_tokens":1500,"avg_user_tokens":180,"avg_assistant_tokens":320}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided conversation sizing parameters.
