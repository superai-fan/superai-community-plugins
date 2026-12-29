# User Preference Profiler (`superai-user-pref-profiler`)

Pure-Python 3.12 stdlib preference extractor, exponential **recency decay** scorer, **conflict resolver**, and structured profile synthesizer for bilingual (English / 中文) user utterances.

纯 Python 3.12 标准库实现的用户偏好提取器，支持中英双语偏好识别、指数**时间衰减评分**、**偏好冲突消解**及结构化画像与提示词片段生成。

## Features / 核心特性

- **Bilingual Signal Extraction / 双语偏好提取**: Extracts `language`, `tone`, `verbosity`, `format`, `code_style`, and `general` preference signals with polarity (`prefer` / `avoid`).
- **Recency Decay Scoring / 时间衰减权重**: Applies configurable exponential half-life decay so recent instructions naturally outweigh stale ones.
- **Conflict Resolution / 冲突消解**: Groups competing signals by `(category, key)`, selects the highest-weight winner, and logs conflict audit entries.
- **Profile Synthesis / 画像合成**: Emits structured JSON (`preferences`, `avoid`, `conflicts`, `style_summary`) plus a prompt-ready instruction block.

## Tool Specs (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `pref_extract` | Extract raw typed preference signals from user messages or utterances. |
| `pref_resolve` | Score preference signals with recency decay and resolve competing conflicts. |
| `pref_synthesize_profile` | Run end-to-end extraction, decay scoring, conflict resolution, and profile synthesis. |

## CLI Usage / 命令行用法

```bash
python src/user_pref_profiler.py --list-tools
python src/user_pref_profiler.py --tool pref_synthesize_profile --args '{"messages": [{"text": "I prefer concise answers in Chinese", "timestamp": "2026-12-20T00:00:00Z"}]}'
```

## Python API Example

```python
from user_pref_profiler import handle_tool

res = handle_tool(
    "pref_synthesize_profile",
    {
        "messages": [
            {"text": "Always use bullet lists", "timestamp": "2026-12-01T00:00:00Z"},
            {"text": "Never use emojis", "timestamp": "2026-12-20T00:00:00Z"},
        ],
        "reference_time": "2026-12-25T00:00:00Z",
    },
)
print(res["result"]["prompt_instructions"])
```

## Links & License

- Homepage: https://superai.fan/plugins/user-pref-profiler
- Repository: https://github.com/superai-fan
- License: MIT
