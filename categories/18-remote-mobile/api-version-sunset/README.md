# api-version-sunset

**Mobile Client Version & Deprecation Matrix / 移动端老版本兼容与下线矩阵管理器**

Pure Python 3.12 stdlib plugin that manages mobile client version compatibility against backend API deprecation and sunset schedules. Evaluates `ok` / `soft_nudge` / `force_upgrade` gates, calculates forced-upgrade user blast radius across active version cohorts, emits RFC 8594 `Sunset`/`Deprecation` response headers, and builds phased bilingual sunset notices.

纯 Python 3.12 标准库插件：管理移动端历史版本与后端 API 废弃/下线时间表兼容性，判定放行/软提示/强制升级策略，测算强更影响用户比例，生成 RFC 8594 `Sunset`/`Deprecation` 响应头与双语分阶段下线通告。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_client_version` | Classify a client SemVer as `ok`, `soft_nudge`, or `force_upgrade` and emit RFC 8594 headers. / 判定客户端版本号处于放行、软提醒或强制升级状态并输出 RFC 8594 头。 |
| `calculate_sunset_blast_radius` | Quantify users impacted by raising `min_supported` or sunsetting an API version. / 计算提升最低支持版本或下线某 API 版本时的受影响用户规模与占比。 |
| `audit_compatibility_matrix` | Validate version-to-API mappings for date ordering, gaps, and expired endpoints still carrying traffic. / 校验版本映射表中的日期顺序、覆盖缺口及已过期但仍有流量的接口。 |
| `build_sunset_notice_plan` | Generate a phased bilingual EN/ZH deprecation notice timeline leading up to the sunset date. / 生成从当前日期至下线日的双语分阶段退场提醒计划。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_version_sunset --list-tools

python -m src.api_version_sunset --tool evaluate_client_version --args '{"client_version":"1.8.2","min_supported":"2.0.0","recommended":"2.4.0","sunset_date":"2026-09-01"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
