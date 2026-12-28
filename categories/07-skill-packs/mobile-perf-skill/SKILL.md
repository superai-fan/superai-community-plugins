---
name: mobile-perf-skill
description: Bilingual mobile performance and battery review skill for auditing cold-start budget, frame pacing, memory footprint, background sync batching, and offline resilience.
---

# Mobile Performance & Battery Review Skill / 移动端性能与耗电评审技能包

## When to Use / 适用场景
- Before releasing major iOS/Android app milestones or SDK updates.
- Investigating slow launches, UI jank, memory pressure crashes, or excessive battery drain.
- 在移动端版本发布前或排查冷启动慢、卡顿掉帧、OOM 闪退及后台耗电问题时执行标准评审。

## Workflow / 标准评审流程
1. **Audit Startup Budget / 审计启动预算**: Call `audit_startup_budget` to check cold/warm launch durations against budgets and flag main-thread blocking init tasks.
2. **Audit Frame Pacing & Memory / 审计帧率与内存**: Call `audit_frame_and_memory` to compare p95 frame times against 60Hz (16.6ms) / 120Hz (8.3ms) targets, jank percentage, and peak heap/RSS headroom.
3. **Audit Battery & Background Sync / 审计后台功耗**: Call `audit_battery_background` to flag frequent wakeups, unbatched sync calls, missing exponential backoff, and continuous high-accuracy location polling.
4. **Audit Offline Resilience / 审计离线容灾**: Call `audit_offline_resilience` to confirm local cache fallback, durable write queue, jittered retry, conflict policy, and payload compression.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_mobile_perf_report` to generate a Markdown release-gate report (`PASS`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Fast launch**: Cold start p90 <= 1800ms, zero synchronous network or disk migration on the UI thread during launch.
- [ ] **Smooth frames**: p95 frame time fits the display refresh budget (<= 16.6ms for 60Hz) and jank rate <= 2%.
- [ ] **Safe memory footprint**: Peak RSS stays below device-tier ceiling with image decoding downsampled and leak checks clean.
- [ ] **Battery-friendly sync**: Background tasks batched/coalesced, wakeups <= 6/hr, backoff enabled, Wi-Fi/charging constraints respected for heavy jobs.
- [ ] **Offline-first UX**: Reads degrade gracefully to local cache, writes queue safely with conflict resolution rules.

## Example / 调用示例
```json
{
  "tool": "audit_startup_budget",
  "args": {
    "cold_start_ms": 1450,
    "cold_budget_ms": 1800,
    "warm_start_ms": 420,
    "init_phases": [
      {"name": "di_graph", "duration_ms": 180, "on_main_thread": true},
      {"name": "analytics_sdk", "duration_ms": 40, "on_main_thread": false}
    ]
  }
}
```
