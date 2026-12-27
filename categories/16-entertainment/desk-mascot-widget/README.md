# Desk Mascot Widget / 桌面萌宠状态挂件

Pure Python 3.12 stdlib plugin powering a lightweight desk mascot state machine with Pomodoro integration, bilingual quips, and standalone inline SVG avatar rendering.

纯 Python 3.12 标准库插件，提供轻量级桌面萌宠状态机、番茄钟联动计数、中英双语互动台词以及独立内联 SVG 萌宠头像渲染。

## Features / 核心特性

- **5-Mood State Machine**: Transitions across `idle`, `focus`, `happy`, `sleep`, and `stretch` with energy and happiness meters.
- **Pomodoro Tie-In**: Tracks completed focus rounds, suggests short/long breaks every 4 Pomodoros, and celebrates milestones.
- **Bilingual Quips**: Curated Chinese and English encouragement lines for every mood.
- **Inline SVG Avatar**: Crisp standalone vector mascot with mood-matched expressions, accessories, color themes, and escaped speech bubbles.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `step_mascot` | Advance the mascot state machine by an event (`start_focus`, `complete_pomodoro`, `short_break`, `long_break`, `pet`, `idle_tick`, `night_mode`, `reset`). |
| `get_mascot_quip` | Fetch deterministic bilingual quips for a chosen mood and language. |
| `render_mascot_svg` | Render a standalone inline SVG desk mascot avatar with optional speech bubble. |

## CLI Usage / 命令行用法

```bash
python -m src.desk_mascot_widget --list-tools
python -m src.desk_mascot_widget --tool render_mascot_svg --args '{"mood":"happy","theme":"sakura"}'
```

## Links & License

- Homepage: https://superai.fan/plugins/desk-mascot-widget
- Community: https://github.com/superai-fan
- License: MIT
