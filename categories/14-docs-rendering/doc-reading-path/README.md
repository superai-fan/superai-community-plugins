# Docs Prerequisite DAG & Learning Path Gen (`doc-reading-path`)

**技术文档前置依赖图与学习路径生成器** — Pure Python 3.12 stdlib engine validating documentation prerequisite DAGs (`id`, `title`, `requires`, `level`, `minutes`), detecting circular dependencies and broken references, computing focused reading paths for any target doc, and rendering Mermaid `flowchart LR` curricula.

## MCP Tools

- `validate_doc_graph`: checks duplicate IDs, missing prerequisites, and circular dependency cycles.
- `build_reading_path`: computes a topologically sorted curriculum (for all docs or pruned to a specific `target_id`) with cumulative reading time.
- `render_curriculum_markdown`: outputs a numbered Markdown syllabus with prerequisites, levels, and total duration.
- `render_dependency_mermaid`: exports a Mermaid `flowchart LR` prerequisite dependency diagram.

## CLI Usage

```bash
python -m src.doc_reading_path --list-tools
python -m src.doc_reading_path --tool build_reading_path --args '{"docs": [{"id": "a", "title": "Intro", "minutes": 5}, {"id": "b", "title": "Deep", "requires": ["a"], "minutes": 15}]}'
```

## 中文说明

纯 Python 标准库技术文档学习路径引擎，自动校验前置依赖环与缺失引用，计算全量或目标导向拓扑阅读顺序及累计耗时，并导出 Mermaid 依赖图。
