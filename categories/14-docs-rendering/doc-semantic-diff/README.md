# Doc Semantic Diff (`doc-semantic-diff`)

Pure-Python 3.12 stdlib diff engine for Markdown and plain text documents supporting paragraph, section, sentence, and line granularities, unified diff generation, moved-section detection, and self-contained side-by-side HTML reports.

## Features / 核心功能

- **`diff_documents`**: Compares two documents at `paragraph`, `section`, `sentence`, or `line` level, returning similarity ratio, unified diff, change statistics, and structured opcodes.
- **`detect_moved_sections`**: Splits Markdown documents by headings and matches reordered or renamed sections using normalized similarity scoring.
- **`render_diff_html`**: Generates a 100% self-contained side-by-side HTML diff summary with inline CSS and escaped text. Zero external resources.

## Usage / 使用方式

```bash
python src/doc_semantic_diff.py --list-tools
python src/doc_semantic_diff.py --tool diff_documents --args '{"before":"Alpha.\n\nBeta.","after":"Alpha.\n\nGamma.","granularity":"paragraph"}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
