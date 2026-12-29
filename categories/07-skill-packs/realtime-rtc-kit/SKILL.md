---
name: realtime-rtc-kit
description: Bilingual real-time WebSocket, WebRTC, and SSE sync review skill for auditing reconnect jitter, heartbeats, gap recovery, backpressure, and presence fanout.
---

# Real-Time Sync & RTC Review Kit / 实时通信与 WebSocket/RTC 评审技能包

## When to Use / 适用场景
- Launching collaborative editors, live dashboards, chat rooms, or notification streams over WebSocket/SSE/WebRTC.
- Preventing reconnect storms after deploys, silent dropped events, slow-client OOMs, or presence broadcast blowups.
- 在实时协同、WebSocket/SSE 长连接、在线状态扇出与断线补齐评审时使用。

## Workflow / 标准评审流程
1. **Audit Reconnect & Heartbeats / 审计重连与心跳**: Call `audit_reconnect_heartbeat` to verify ping/pong intervals, timeouts, exponential backoff with jitter, and server-side drain notices.
2. **Audit Gap Recovery / 审计序号断层补齐**: Call `audit_gap_recovery` for monotonic sequence IDs, resume cursor/Last-Event-ID, replay buffer window, snapshot fallback, and client dedup.
3. **Audit Backpressure & Presence / 审计背压与在线状态扇出**: Call `audit_backpressure_and_fanout` for bounded per-client send buffers, slow-consumer policies, throttled presence updates, and room-size caps.
4. **Estimate Fanout Bandwidth / 估算扇出带宽**: Call `estimate_fanout_bandwidth` across active clients, publish rate, room fanout, and payload bytes.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_realtime_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Jittered reconnects**: Exponential backoff + random jitter prevents synchronized reconnect floods after server restarts.
- [ ] **Lossless resume**: Monotonic seq IDs + replay buffer + snapshot fallback handle dropped packets cleanly.
- [ ] **Bounded slow-consumer queues**: Slow clients disconnect/coalesce rather than exhausting server memory.
- [ ] **Throttled presence**: Room sizes capped and presence heartbeats debounced/delta-encoded.

## Example / 调用示例
```json
{
  "tool": "estimate_fanout_bandwidth",
  "args": {
    "messages_per_sec": 200,
    "avg_subscribers_per_msg": 50,
    "avg_payload_bytes": 256
  }
}
```
