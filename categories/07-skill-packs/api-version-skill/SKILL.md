---
name: api-version-skill
description: API deprecation and sunsetting lifecycle skill guiding RFC 8594 Sunset/Deprecation headers, compatibility windows, consumer impact matrix, migration checklists, and bilingual deprecation announcements. / API 弃用与下线生命周期技能包。
---

# API Deprecation & Sunset Skill / API 弃用与下线技能包

Use this skill when retiring an API version, deprecating endpoints, emitting **RFC 8594** headers, or coordinating consumer migrations.
在弃用旧版 API、下线接口、配置 **RFC 8594** `Sunset`/`Deprecation` 响应头或推进调用方迁移时使用本技能。

## Lifecycle Principles / 生命周期原则

1. **Signal Early via Standards / 标准响应头预警**: Emit `Deprecation` and `Sunset` (RFC 8594 HTTP-date) plus `Link: <...>; rel="successor-version"` on every deprecated endpoint.
2. **Proportional Notice Windows / 分级兼容窗口**: Enforce minimum lead times (`public`: 180 days, `partner`: 90 days, `internal`: 30 days).
3. **Brownouts Before Shutdown / 正式下线前灰度演练**: Schedule short, announced brownout windows to uncover forgotten integrations safely.
4. **Track Real Traffic / 追踪真实流量**: Gate final sunset on active unmigrated consumer traffic dropping below agreed thresholds.

## Recommended Workflow / 推荐工作流

1. **Generate Headers (`build_deprecation_headers`)**: Format RFC 8594 `Deprecation`, `Sunset`, and `Link` headers cleanly.
2. **Plan Timeline (`plan_sunset_timeline`)**: Compute announce, header rollout, brownout, freeze, and sunset dates while checking minimum notice windows.
3. **Audit Consumer Impact (`audit_consumer_impact`)**: Summarize migrated vs unmigrated consumers, residual daily calls, and high-touch outreach list.
4. **Build Checklist (`build_migration_checklist`)**: Generate a step-by-step migration and retirement checklist.
5. **Render Bilingual Notice (`render_deprecation_notice`)**: Output an EN/ZH Markdown deprecation announcement ready for developer portals.

## Example / 示例

```python
from src.api_version_skill import handle_tool

hdrs = handle_tool(
    "build_deprecation_headers",
    {
        "deprecation_date": "2026-12-01",
        "sunset_date": "2027-06-01",
        "successor_url": "https://api.example.com/v2/orders",
        "docs_url": "https://example.com/docs/migrate-v2",
    },
)
print(hdrs["result"]["headers"])
```
