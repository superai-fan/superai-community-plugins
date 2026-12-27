# Declarative Sequence Diagram SVG Engine (`diagram-seq-svg`)

**声明式时序图纯 SVG 渲染引擎** — Pure Python 3.12 stdlib engine compiling declarative JSON sequence specifications (actors, sync/async/return/self messages, notes, and `alt`/`opt`/`loop` blocks) into standalone light/dark SVG diagrams and Mermaid `sequenceDiagram` text.

## MCP Tools

- `validate_sequence_spec`: verifies actor uniqueness, message endpoints, valid step kinds, and balanced alt/loop blocks.
- `render_sequence_svg`: renders a zero-CDN accessible SVG sequence diagram with arrowheads, dashed returns, self-call loops, notes, and frame blocks.
- `render_sequence_mermaid`: exports an equivalent Mermaid `sequenceDiagram` Markdown snippet.
- `summarize_interactions`: computes actor fan-in/fan-out, message counts by kind, and busiest communication pairs.

## CLI Usage

```bash
python -m src.diagram_seq_svg --list-tools
python -m src.diagram_seq_svg --tool render_sequence_mermaid --args '{"spec": {"actors": [{"id": "u", "label": "User"}, {"id": "a", "label": "API"}], "steps": [{"from": "u", "to": "a", "label": "GET /health"}]}}'
```

## 中文说明

纯 Python 标准库声明式时序图引擎，支持同步、异步、返回、自调用消息、注释框及 alt/opt/loop 组合框，可同时输出暗亮双主题纯 SVG 与 Mermaid 源码。
