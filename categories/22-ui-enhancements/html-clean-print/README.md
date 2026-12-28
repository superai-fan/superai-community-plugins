# Article HTML to Clean Print-Reader View (`html-clean-print`)

网页正文 HTML 转清爽阅读打印版编译器。

Pure Python 3.12 stdlib `html.parser` sanitizer & reader-view compiler that strips boilerplate (`<script>`, `<style>`, `<nav>`, `<aside>`, `<footer>`, `<iframe>`, `<form>`, inline `style`/`on*` handlers, and ad/promo wrappers), preserves semantic headings, paragraphs, lists, tables, blockquotes, code blocks, and safe links, and wraps everything inside a crisp zero-CDN print-ready HTML document (`@media print` link URL reveal, page-break hygiene, readable line measure).

纯 Python 3.12 标准库 `html.parser` 网页正文清洗与阅读打印版编译器，安全剔除脚本、导航、侧栏、广告及内联样式，生成零外部 CDN、适配打印分页的清爽阅读版 HTML。

## MCP Tools / 工具列表

1. **`sanitize_article_html`**: Strips clutter tags, event handlers, inline styles, and unsafe `javascript:`/`data:` URLs while keeping semantic article tags cleanly balanced.
   清洗冗余标签、事件属性、内联样式及不安全链接协议，保留规范的正文语义结构。
2. **`extract_article_stats`**: Computes word count, estimated reading minutes, heading count, code-block count, and link count from raw or sanitized HTML.
   统计文章字数、预计阅读时长、标题数、代码块数及链接数量。
3. **`render_reader_print_html`**: Compiles cleaned article HTML into a standalone zero-CDN reader & print-ready document with `@media print` styling, `break-inside: avoid` for code/tables/figures, and optional reading-time header.
   将清洗后的正文封装为独立零 CDN 阅读打印版 HTML 文档，内置打印分页与行宽优化。
4. **`extract_plain_text`**: Converts HTML article content into cleanly formatted plain text paragraphs with zero markup noise.
   将正文 HTML 提取为干净的纯文本段落。

## CLI Usage / 命令行用法

```bash
python -m src.html_clean_print --list-tools
python -m src.html_clean_print --tool sanitize_article_html --args '{"html":"<nav>Menu</nav><article><h1>Hello</h1><p style=\"color:red\">Body</p></article>"}'
python -m src.html_clean_print --tool render_reader_print_html --args '{"title":"Guide","html":"<article><h1>Guide</h1><p>Readable copy.</p></article>"}'
python -m src.html_clean_print --tool extract_article_stats --args '{"html":"<h1>Title</h1><p>One two three four.</p>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
