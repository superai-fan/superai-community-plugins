# HTML Heading Tree & Skip-Link Injector (`html-outline-toc`)

HTML 标题大纲提取与跳过导航注入器。

Pure Python 3.12 stdlib `html.parser` utility that extracts flat & nested `<h1>`–`<h6>` heading trees, auto-slugifies missing heading IDs, flags **WCAG 1.3.1 / 2.4.6** outline defects (missing/multiple `<h1>`, skipped heading levels like `h2 -> h4`, empty headings), builds clean accessible `<nav aria-label="Table of contents">` markup, and injects skip-to-main anchor links.

纯 Python 3.12 标准库 `html.parser` 标题大纲与目录工具，提取 `<h1>`–`<h6>` 树状结构、检测跳级/缺失/空标题问题，生成无障碍 `<nav>` 目录并支持一键注入跳过导航锚点。

## MCP Tools / 工具列表

1. **`extract_heading_outline`**: Parses HTML `<h1>`–`<h6>` headings into flat list + nested tree with auto-slugified IDs and line numbers.
   提取扁平列表与嵌套树状标题大纲并自动生成唯一锚点 ID。
2. **`audit_heading_hierarchy`**: Flags missing/multiple `<h1>`, skipped heading levels (`h1 -> h3`), empty headings, and duplicate IDs.
   审计缺失或多 `<h1>`、标题跳级、空标题与重复锚点 ID 问题。
3. **`generate_toc_nav_html`**: Generates clean, zero-CDN accessible `<nav aria-label="Table of contents">` nested `<ol>` markup linking to heading IDs.
   生成零外部 CDN、可访问的嵌套 `<ol>` 目录导航 HTML。
4. **`inject_skip_link`**: Prepends a keyboard-accessible skip-to-main anchor right after `<body>` (or top of fragment) pointing to an existing or newly added `#main-content` target.
   在文档顶部注入键盘友好的跳过导航锚点并确保目标 `#main-content` 存在。

## CLI Usage / 命令行用法

```bash
python -m src.html_outline_toc --list-tools
python -m src.html_outline_toc --tool extract_heading_outline --args '{"html":"<h1>Guide</h1><h2>Setup</h2><h3>Install</h3>"}'
python -m src.html_outline_toc --tool audit_heading_hierarchy --args '{"html":"<h1>Title</h1><h3>Skipped</h3>"}'
python -m src.html_outline_toc --tool generate_toc_nav_html --args '{"html":"<h1>Doc</h1><h2>Intro</h2><h2>API</h2>"}'
python -m src.html_outline_toc --tool inject_skip_link --args '{"html":"<body><main><h1>Hello</h1></main></body>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
