# Header/Nav/Main/Aside/Footer Landmark QA (`aria-nav-landmark`)

页面主导航与语义地标唯一性审计器。

Pure Python 3.12 stdlib `html.parser` auditor verifying **WCAG 2.4.1 Bypass Blocks** and **WAI-ARIA Landmark** structure: single top-level `<main>`, unique accessible names across multiple `<nav>`/`<aside>`/`<region>` landmarks, valid skip-to-content links pointing to existing IDs, proper top-level `<header>`/`<footer>` scoping, and orphaned content outside landmarks.

纯 Python 3.12 标准库 `html.parser` 审计器，检查页面语义地标结构完整性：`<main>` 唯一性、多个 `<nav>`/`<aside>` 区分标签、跳过主内容链接目标有效性及 `<header>`/`<footer>` 合法嵌套层级。

## MCP Tools / 工具列表

1. **`extract_landmark_tree`**: Builds a hierarchical landmark outline of `<header>`, `<nav>`, `<main>`, `<aside>`, `<footer>`, `<form>`, `<search>`, and explicit `role="..."` landmark regions.
   提取页面所有隐式与显式 ARIA 语义地标的层级树与可访问名称。
2. **`audit_landmarks_aria`**: Verifies `<main>` presence & uniqueness, duplicate unlabeled `<nav>`/`<aside>` regions, top-level `<header>`/`<footer>` nesting, `<section>`/`role="region"` labeling, and redundant role warnings.
   校验 `<main>` 唯一性、重复地标命名区分、页眉页脚嵌套及冗余 role 提示。
3. **`audit_skip_link`**: Checks whether the document provides an early skip-to-content anchor (`href="#..."`) whose target exists and maps to `<main>` (or primary content container).
   检查页面顶部是否提供有效的跳过导航链接及其目标元素合法性。
4. **`generate_landmark_skeleton_html`**: Emits a clean, zero-CDN, WCAG-compliant HTML5 page shell with skip link, labeled primary/footer navigation, unique `<main>`, optional `<aside>`, and `<footer>`.
   生成零外部 CDN、符合 WCAG 规范的语义化 HTML5 页面地标骨架。

## CLI Usage / 命令行用法

```bash
python -m src.aria_nav_landmark --list-tools
python -m src.aria_nav_landmark --tool extract_landmark_tree --args '{"html":"<header></header><nav aria-label=\"Main\"></nav><main id=\"main\"></main><footer></footer>"}'
python -m src.aria_nav_landmark --tool audit_landmarks_aria --args '{"html":"<nav></nav><nav></nav><main></main><main></main>"}'
python -m src.aria_nav_landmark --tool audit_skip_link --args '{"html":"<a href=\"#content\">Skip to content</a><main id=\"content\"></main>"}'
python -m src.aria_nav_landmark --tool generate_landmark_skeleton_html --args '{"title":"Docs","include_aside":true}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
