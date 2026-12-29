# Resume ATS Renderer (`resume-ats-render`)

Pure-Python 3.12 stdlib plugin for validating structured JSON Resume objects, scoring ATS keyword match against job descriptions, checking resume completeness, and rendering clean bilingual Markdown and print-ready self-contained HTML.

## Features / 核心功能

- **`validate_resume`**: Checks required/recommended JSON Resume sections (`basics`, `work`, `education`, `skills`, `projects`), validates emails and date formats, and computes a weighted completeness score (0–100).
- **`score_ats_match`**: Matches resume content against explicit target keywords or extracted job-description terms, reporting match rate, matched/missing keywords, and frequency counts.
- **`render_resume`**: Generates bilingual (`en` or `zh`) clean Markdown and 100% self-contained print-ready HTML with inline CSS and escaped fields.

## Usage / 使用方式

```bash
python src/resume_ats_render.py --list-tools
python src/resume_ats_render.py --tool validate_resume --args '{"resume":{"basics":{"name":"Alice","email":"alice@example.com"}}}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
