# Multi-Language SDK Release Parity Auditor (`api-sdk-changelog`)

**多语言 SDK 发版特性对齐审计器** — Pure Python 3.12 stdlib auditor comparing feature matrices, SemVer versions, and deprecations across Python, TypeScript, Go, Java, or any custom SDK targets.

## MCP Tools

- `audit_sdk_parity`: detects missing/lagging features relative to a canonical feature list or baseline SDK, plus per-SDK parity scores.
- `detect_version_drift`: compares SDK SemVer strings (`MAJOR.MINOR.PATCH`) against the highest released version, flagging major/minor/patch lag.
- `extract_deprecations`: collects deprecated or sunset features across SDKs and highlights inconsistent deprecation states.
- `render_parity_report`: generates a structured Markdown parity matrix and remediation summary.

## CLI Usage

```bash
python -m src.api_sdk_changelog --list-tools
python -m src.api_sdk_changelog --tool detect_version_drift --args '{"sdks": {"python": {"version": "2.3.0"}, "go": {"version": "2.1.0"}}}'
```

## 中文说明

基于纯 Python 标准库对比多语言 SDK 发版特性矩阵、版本号漂移和弃用状态不一致项，并输出可直接贴入 Release Notes 的 Markdown 对齐矩阵报告。
