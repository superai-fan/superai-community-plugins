# UML Sequence Diagram SVG Generator / UML 时序图 DSL 解析与 SVG 生成器

Pure-Python 3.12 stdlib UML sequence-diagram DSL parser, validator, and accessible dark/light SVG renderer with zero external dependencies and zero network calls.
纯 Python 3.12 标准库 UML 时序图 DSL 解析与无障碍 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-sequence-gen>
- License: MIT

## Features / 核心功能

- **Sequence DSL Parser**: Supports `participant`, sync/async/return arrows (`->>`, `-->>`, `->`, `-->`), self-calls, `activate`/`deactivate`, `note over`, and `alt`/`loop`/`opt` frames.
  **时序图 DSL 解析**：支持参与者、多种消息箭头、自调用、激活条、备注与条件/循环框。
- **Static Validation & Stats**: Flags unclosed frames, unbalanced activations, and reports message counts and busiest participant.
  **校验与统计**：检测未闭合框与未配对激活条并输出交互统计。
- **Accessible SVG & Mermaid Export**: Emits dark/light SVGs with safe XML escaping, `<title>` tooltips, and clean normalized Mermaid output.
  **SVG 与 Mermaid 导出**：输出明暗主题无障碍 SVG 与标准化 Mermaid 源码。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_sequence_dsl` | Parse sequence DSL text into structured participants, messages, frames, and notes. |
| `validate_sequence_dsl` | Validate balanced frames, activation blocks, and message references. |
| `compute_sequence_stats` | Compute participant count, message count, self-calls, and busiest actor. |
| `render_sequence_svg` | Render an accessible dark/light UML sequence diagram SVG. |
| `export_mermaid_sequence` | Normalize DSL text into clean Mermaid `sequenceDiagram` format. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_sequence_gen --list-tools
python -m src.svg_sequence_gen --tool compute_sequence_stats --args '{"dsl":"participant A\nparticipant B\nA->>B: hello\nB-->>A: ok"}'
```

## Python API Example / Python 调用示例

```python
from src.svg_sequence_gen import handle_tool

out = handle_tool("render_sequence_svg", {
    "dsl": "participant Client\nparticipant API\nClient->>API: POST /login\nAPI-->>Client: 200 OK",
    "title": "Auth Flow",
})
print(out["ok"], out["result"]["message_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
