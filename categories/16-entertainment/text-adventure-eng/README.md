# Text Adventure Engine / 互动文字冒险引擎

Pure Python 3.12 stdlib plugin for deterministic interactive fiction and branching stories with room graphs, inventory, conditional flags, JSON snapshots, and graph validation.

纯 Python 3.12 标准库插件，用于构建确定性互动文字冒险与分支剧情，内置房间图、背包道具、条件旗标、JSON 存档读档与连通性校验。

## Features / 核心特性

- **Deterministic State Transitions**: Step through choices with item/flag prerequisites and side effects.
- **Built-in Sample Story**: Ships with *Clockwork Conservatory* (齿轮温室) ready to play.
- **Save / Load Snapshots**: Portable JSON snapshots with SHA-256 integrity verification.
- **Blueprint Validator**: Detects broken room exits, unreachable rooms, dead-ends, and duplicate choice IDs.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `start_story` | Start a new session from the built-in sample or a custom story blueprint. |
| `step_story` | Advance the story by `choice_id`, checking conditions and updating state. |
| `load_snapshot` | Restore and verify a serialized JSON snapshot against a blueprint. |
| `validate_story` | Audit a story graph for broken links, unreachable rooms, and dead-ends. |

## CLI Usage / 命令行用法

```bash
python -m src.text_adventure_eng --list-tools
python -m src.text_adventure_eng --tool start_story --args '{}'
```

## Links & License

- Homepage: https://superai.fan/plugins/text-adventure-eng
- Community: https://github.com/superai-fan
- License: MIT
