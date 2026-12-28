# Memory Persona Map / 用户画像与偏好属性消解器

Pure-Python 3.12 stdlib user-preference and persona attribute reconciler.
纯 Python 3.12 标准库离线用户偏好与画像属性消解插件。

- Homepage: <https://superai.fan/plugins/memory-persona-map>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Explicit vs Inferred Merging**: Prioritizes explicit and pinned preferences while decaying inferred traits over time.
  **显式与推断融合**：优先保留显式与置顶偏好，并对推断特征施加时间衰减。
- **Contradiction Detection**: Identifies conflicting trait values and opposite-polarity preferences across keys.
  **矛盾偏好检测**：识别同键不同值与正反极性冲突的用户特征。
- **Pinned Overrides**: Protects locked attributes from being overwritten by lower-priority or newer inferred guesses.
  **置顶覆盖保护**：阻止低优先级或推断属性覆盖用户锁定的配置项。
- **Compact Profile Rendering**: Emits a token-budgeted persona profile summary block in Markdown or structured key-value form.
  **紧凑画像渲染**：在 token 预算内生成适用于上下文注入的精简画像摘要。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `reconcile_traits` | Merge explicit/inferred/pinned traits with confidence decay into a canonical profile. |
| `detect_contradictions` | Find conflicting values and opposing polarity traits across persona records. |
| `render_profile` | Render a compact persona profile block capped by a character/token budget. |
| `diff_profiles` | Compare baseline vs updated canonical profiles into added, removed, and changed traits. |
| `explain_trait` | Return candidate scoring breakdown explaining why a winning value was selected. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_persona_map --list-tools
python -m src.memory_persona_map --tool reconcile_traits --args '{"traits": [{"key": "lang", "value": "zh-CN", "origin": "explicit", "confidence": 0.9}]}'
```

## Python API Example / Python 调用示例

```python
from src.memory_persona_map import handle_tool

traits = [
    {"key": "tone", "value": "concise", "origin": "explicit", "confidence": 0.9, "age_days": 5},
    {"key": "tone", "value": "verbose", "origin": "inferred", "confidence": 0.85, "age_days": 1},
]
out = handle_tool("reconcile_traits", {"traits": traits})
print(out["ok"], out["result"]["profile"]["tone"]["value"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
