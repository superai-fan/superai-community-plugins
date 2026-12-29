"""Pure-Python worldbuilding continuity checker, branching story verifier, and zero-CDN lore wiki exporter."""

from __future__ import annotations

import argparse
import html
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-story-world-forge"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_world_continuity",
        "description": "Validate worldbuilding entities (factions, characters, locations, events, artifacts) for continuity issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "world": {"type": "object", "description": "World dict with factions, characters, locations, events, artifacts."},
            },
            "required": ["world"],
        },
    },
    {
        "name": "verify_branching_story",
        "description": "Check an interactive branching story graph for unreachable nodes, dead ends, dangling targets, soft-locks, and flag issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "story": {"type": "object", "description": "Story dict with start_node and nodes list."},
            },
            "required": ["story"],
        },
    },
    {
        "name": "query_lore_timeline",
        "description": "Query and sort world lore by year range, faction, character, location, or tag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "world": {"type": "object", "description": "World data dictionary."},
                "year_from": {"type": "integer", "description": "Minimum year inclusive."},
                "year_to": {"type": "integer", "description": "Maximum year inclusive."},
                "faction_id": {"type": "string", "description": "Filter by faction ID."},
                "character_id": {"type": "string", "description": "Filter by character ID."},
                "location_id": {"type": "string", "description": "Filter by location ID."},
                "tag": {"type": "string", "description": "Filter by tag."},
            },
            "required": ["world"],
        },
    },
    {
        "name": "export_lore_wiki",
        "description": "Generate a standalone zero-CDN HTML lore wiki and normalized JSON index from a world dict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "world": {"type": "object", "description": "World data dictionary."},
                "include_story": {"type": "object", "description": "Optional branching story dict to embed in wiki."},
            },
            "required": ["world"],
        },
    },
]


def _index_entities(items: list[dict[str, Any]], kind: str, issues: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            issues.append({"severity": "error", "code": "invalid_entity", "entity": f"{kind}[{idx}]", "message": "Entity must be an object."})
            continue
        ent_id = str(raw.get("id", "")).strip()
        if not ent_id:
            issues.append({"severity": "error", "code": "missing_id", "entity": f"{kind}[{idx}]", "message": "Entity is missing required 'id'."})
            continue
        if ent_id in index:
            issues.append({"severity": "error", "code": "duplicate_id", "entity": f"{kind}:{ent_id}", "message": f"Duplicate {kind} id '{ent_id}'."})
            continue
        index[ent_id] = raw
    return index


def _detect_event_cycles(events_by_id: dict[str, dict[str, Any]]) -> list[list[str]]:
    visited: dict[str, int] = {}
    cycles: list[list[str]] = []

    def dfs(node_id: str, stack: list[str]) -> None:
        visited[node_id] = 1
        stack.append(node_id)
        for prereq in events_by_id.get(node_id, {}).get("requires_events", []) or []:
            if prereq not in events_by_id:
                continue
            state = visited.get(prereq, 0)
            if state == 1:
                start = stack.index(prereq)
                cycles.append(stack[start:] + [prereq])
            elif state == 0:
                dfs(prereq, stack)
        stack.pop()
        visited[node_id] = 2

    for eid in sorted(events_by_id):
        if visited.get(eid, 0) == 0:
            dfs(eid, [])
    return cycles


def check_world_continuity(world: dict[str, Any]) -> dict[str, Any]:
    """Validate cross-references, lifespans, faction diplomacy, and timeline logic."""
    if not isinstance(world, dict):
        raise ValueError("world must be a dictionary.")
    issues: list[dict[str, str]] = []
    factions = _index_entities(list(world.get("factions", []) or []), "faction", issues)
    characters = _index_entities(list(world.get("characters", []) or []), "character", issues)
    locations = _index_entities(list(world.get("locations", []) or []), "location", issues)
    events = _index_entities(list(world.get("events", []) or []), "event", issues)
    artifacts = _index_entities(list(world.get("artifacts", []) or []), "artifact", issues)

    referenced_factions: set[str] = set()
    referenced_characters: set[str] = set()
    referenced_locations: set[str] = set()

    for fid, fac in factions.items():
        allies = set(fac.get("allies", []) or [])
        rivals = set(fac.get("rivals", []) or [])
        for both in sorted(allies & rivals):
            issues.append(
                {
                    "severity": "error",
                    "code": "faction_self_contradiction",
                    "entity": f"faction:{fid}",
                    "message": f"Faction '{fid}' lists '{both}' as both ally and rival.",
                }
            )
        for other in sorted(allies):
            referenced_factions.add(other)
            if other not in factions:
                issues.append({"severity": "error", "code": "dangling_faction", "entity": f"faction:{fid}", "message": f"Ally '{other}' does not exist."})
            elif fid in set(factions[other].get("rivals", []) or []):
                issues.append({"severity": "error", "code": "diplomacy_conflict", "entity": f"faction:{fid}", "message": f"'{fid}' calls '{other}' an ally, but '{other}' lists '{fid}' as a rival."})
            elif fid not in set(factions[other].get("allies", []) or []):
                issues.append({"severity": "warning", "code": "asymmetric_ally", "entity": f"faction:{fid}", "message": f"Alliance '{fid}' -> '{other}' is not reciprocated."})
        for other in sorted(rivals):
            referenced_factions.add(other)
            if other not in factions:
                issues.append({"severity": "error", "code": "dangling_faction", "entity": f"faction:{fid}", "message": f"Rival '{other}' does not exist."})
        hq = fac.get("headquarters")
        if hq:
            referenced_locations.add(hq)
            if hq not in locations:
                issues.append({"severity": "error", "code": "dangling_location", "entity": f"faction:{fid}", "message": f"Headquarters location '{hq}' does not exist."})

    for cid, char in characters.items():
        birth = char.get("birth_year")
        death = char.get("death_year")
        if birth is not None and death is not None and int(death) < int(birth):
            issues.append({"severity": "error", "code": "invalid_lifespan", "entity": f"character:{cid}", "message": f"Death year ({death}) precedes birth year ({birth})."})
        fac_id = char.get("faction_id")
        if fac_id:
            referenced_factions.add(fac_id)
            if fac_id not in factions:
                issues.append({"severity": "error", "code": "dangling_faction", "entity": f"character:{cid}", "message": f"Faction '{fac_id}' does not exist."})
        home = char.get("home_location")
        if home:
            referenced_locations.add(home)
            if home not in locations:
                issues.append({"severity": "error", "code": "dangling_location", "entity": f"character:{cid}", "message": f"Home location '{home}' does not exist."})

    char_year_locations: dict[tuple[str, int], list[tuple[str, str]]] = {}
    for eid, ev in events.items():
        ev_year = ev.get("year")
        loc_id = ev.get("location_id")
        if loc_id:
            referenced_locations.add(loc_id)
            if loc_id not in locations:
                issues.append({"severity": "error", "code": "dangling_location", "entity": f"event:{eid}", "message": f"Location '{loc_id}' does not exist."})
        for fid in ev.get("factions", []) or []:
            referenced_factions.add(fid)
            if fid not in factions:
                issues.append({"severity": "error", "code": "dangling_faction", "entity": f"event:{eid}", "message": f"Faction '{fid}' does not exist."})
        for aid in ev.get("artifacts", []) or []:
            if aid not in artifacts:
                issues.append({"severity": "error", "code": "dangling_artifact", "entity": f"event:{eid}", "message": f"Artifact '{aid}' does not exist."})
        for cid in ev.get("characters", []) or []:
            referenced_characters.add(cid)
            if cid not in characters:
                issues.append({"severity": "error", "code": "dangling_character", "entity": f"event:{eid}", "message": f"Character '{cid}' does not exist."})
                continue
            if ev_year is not None:
                yr = int(ev_year)
                ch = characters[cid]
                if ch.get("birth_year") is not None and yr < int(ch["birth_year"]):
                    issues.append({"severity": "error", "code": "character_before_birth", "entity": f"event:{eid}", "message": f"Character '{cid}' appears in year {yr} before birth ({ch['birth_year']})."})
                if ch.get("death_year") is not None and yr > int(ch["death_year"]):
                    issues.append({"severity": "error", "code": "character_after_death", "entity": f"event:{eid}", "message": f"Character '{cid}' appears in year {yr} after death ({ch['death_year']})."})
                if loc_id:
                    char_year_locations.setdefault((cid, yr), []).append((eid, loc_id))
        for prereq in ev.get("requires_events", []) or []:
            if prereq not in events:
                issues.append({"severity": "error", "code": "dangling_event", "entity": f"event:{eid}", "message": f"Prerequisite event '{prereq}' does not exist."})
            elif ev_year is not None and events[prereq].get("year") is not None:
                if int(events[prereq]["year"]) > int(ev_year):
                    issues.append({"severity": "error", "code": "timeline_inversion", "entity": f"event:{eid}", "message": f"Event '{eid}' ({ev_year}) depends on later event '{prereq}' ({events[prereq]['year']})."})

    for (cid, yr), entries in char_year_locations.items():
        locs = {loc for _, loc in entries}
        if len(locs) > 1:
            ev_names = ", ".join(eid for eid, _ in entries)
            issues.append({"severity": "warning", "code": "location_overlap", "entity": f"character:{cid}", "message": f"Character '{cid}' is placed in multiple locations {sorted(locs)} in year {yr} ({ev_names})."})

    for cycle in _detect_event_cycles(events):
        issues.append({"severity": "error", "code": "event_cycle", "entity": f"event:{cycle[0]}", "message": f"Circular event dependency: {' -> '.join(cycle)}."})

    for aid, art in artifacts.items():
        owner = art.get("owner_id")
        if owner and owner not in characters and owner not in factions:
            issues.append({"severity": "error", "code": "dangling_owner", "entity": f"artifact:{aid}", "message": f"Artifact owner '{owner}' is neither a known character nor faction."})

    for cid in sorted(characters):
        if cid not in referenced_characters:
            issues.append({"severity": "info", "code": "orphan_character", "entity": f"character:{cid}", "message": f"Character '{cid}' is not referenced in any event."})
    for lid in sorted(locations):
        if lid not in referenced_locations:
            issues.append({"severity": "info", "code": "orphan_location", "entity": f"location:{lid}", "message": f"Location '{lid}' is not referenced anywhere."})

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]
    infos = [i for i in issues if i["severity"] == "info"]
    return {
        "valid": len(errors) == 0,
        "title": str(world.get("title", "Untitled World")),
        "counts": {
            "factions": len(factions),
            "characters": len(characters),
            "locations": len(locations),
            "events": len(events),
            "artifacts": len(artifacts),
            "errors": len(errors),
            "warnings": len(warnings),
            "infos": len(infos),
        },
        "issues": issues,
    }


def verify_branching_story(story: dict[str, Any]) -> dict[str, Any]:
    """Analyze a branching story graph for reachability, dead ends, soft-locks, and flag flow."""
    if not isinstance(story, dict):
        raise ValueError("story must be a dictionary.")
    nodes_raw = list(story.get("nodes", []) or [])
    if not nodes_raw:
        raise ValueError("story.nodes cannot be empty.")
    issues: list[dict[str, str]] = []
    nodes = _index_entities(nodes_raw, "node", issues)
    start_node = str(story.get("start_node", "")).strip()
    if start_node not in nodes:
        raise ValueError(f"start_node {start_node!r} is not present in story.nodes.")

    adj: dict[str, list[str]] = {nid: [] for nid in nodes}
    rev_adj: dict[str, list[str]] = {nid: [] for nid in nodes}
    endings = {nid for nid, data in nodes.items() if bool(data.get("ending", False))}
    required_flags: set[str] = set()
    set_flags: set[str] = set()
    dangling_targets: list[dict[str, str]] = []

    for nid, data in nodes.items():
        for flag in data.get("sets", []) or []:
            set_flags.add(str(flag))
        for flag in data.get("requires", []) or []:
            required_flags.add(str(flag))
        for choice in data.get("choices", []) or []:
            for flag in choice.get("sets", []) or []:
                set_flags.add(str(flag))
            for flag in choice.get("requires", []) or []:
                required_flags.add(str(flag))
            target = str(choice.get("target", "")).strip()
            if target not in nodes:
                dangling_targets.append({"from": nid, "target": target, "label": str(choice.get("label", ""))})
                issues.append({"severity": "error", "code": "dangling_target", "entity": f"node:{nid}", "message": f"Choice '{choice.get('label', '')}' points to missing node '{target}'."})
            else:
                adj[nid].append(target)
                rev_adj[target].append(nid)

    # Forward BFS from start_node for reachability and shortest path to endings.
    distances: dict[str, int] = {start_node: 0}
    queue: deque[str] = deque([start_node])
    while queue:
        curr = queue.popleft()
        for nxt in adj[curr]:
            if nxt not in distances:
                distances[nxt] = distances[curr] + 1
                queue.append(nxt)
    reachable = set(distances.keys())
    unreachable = sorted(set(nodes.keys()) - reachable)
    for nid in unreachable:
        issues.append({"severity": "warning", "code": "unreachable_node", "entity": f"node:{nid}", "message": f"Node '{nid}' cannot be reached from '{start_node}'."})

    # Reverse BFS from endings to find soft-lock nodes (reachable nodes with no path to any ending).
    can_reach_ending: set[str] = set(endings)
    rqueue: deque[str] = deque(endings)
    while rqueue:
        curr = rqueue.popleft()
        for prev in rev_adj[curr]:
            if prev not in can_reach_ending:
                can_reach_ending.add(prev)
                rqueue.append(prev)

    dead_ends = sorted(nid for nid in nodes if not adj[nid] and nid not in endings)
    for nid in dead_ends:
        issues.append({"severity": "error", "code": "dead_end", "entity": f"node:{nid}", "message": f"Non-ending node '{nid}' has no outgoing choices."})

    soft_locked = sorted(nid for nid in reachable if nid not in can_reach_ending and nid not in dead_ends)
    for nid in soft_locked:
        issues.append({"severity": "error", "code": "soft_lock_cycle", "entity": f"node:{nid}", "message": f"Reachable node '{nid}' cannot reach any ending (soft-lock cycle)."})

    unreachable_endings = sorted(endings - reachable)
    for eid in unreachable_endings:
        issues.append({"severity": "warning", "code": "unreachable_ending", "entity": f"node:{eid}", "message": f"Ending '{eid}' is unreachable from start."})

    missing_flags = sorted(required_flags - set_flags)
    for flag in missing_flags:
        issues.append({"severity": "warning", "code": "unset_flag", "entity": "story", "message": f"Flag '{flag}' is required by a node/choice but never set anywhere."})

    ending_distances = {eid: distances[eid] for eid in sorted(endings & reachable)}
    shortest_ending = min(ending_distances.values()) if ending_distances else None
    has_errors = any(i["severity"] == "error" for i in issues)
    return {
        "valid": not has_errors,
        "start_node": start_node,
        "node_count": len(nodes),
        "ending_count": len(endings),
        "reachable_nodes": sorted(reachable),
        "unreachable_nodes": unreachable,
        "dead_ends": dead_ends,
        "soft_locked_nodes": soft_locked,
        "dangling_targets": dangling_targets,
        "reachable_endings": ending_distances,
        "unreachable_endings": unreachable_endings,
        "shortest_path_to_ending": shortest_ending,
        "unset_flags": missing_flags,
        "issues": issues,
    }


def query_lore_timeline(
    world: dict[str, Any],
    year_from: int | None = None,
    year_to: int | None = None,
    faction_id: str | None = None,
    character_id: str | None = None,
    location_id: str | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    """Filter world events into a sorted chronological timeline with entity summaries."""
    events = list(world.get("events", []) or [])
    filtered: list[dict[str, Any]] = []
    for ev in events:
        yr = ev.get("year")
        if year_from is not None and (yr is None or int(yr) < year_from):
            continue
        if year_to is not None and (yr is None or int(yr) > year_to):
            continue
        if faction_id and faction_id not in (ev.get("factions", []) or []):
            continue
        if character_id and character_id not in (ev.get("characters", []) or []):
            continue
        if location_id and ev.get("location_id") != location_id:
            continue
        if tag and tag not in (ev.get("tags", []) or []):
            continue
        filtered.append(ev)
    filtered.sort(key=lambda e: (e.get("year", 10**9), str(e.get("id", ""))))
    factions = list(world.get("factions", []) or [])
    relation_matrix: dict[str, dict[str, str]] = {}
    for fac in factions:
        fid = str(fac.get("id", ""))
        allies = set(fac.get("allies", []) or [])
        rivals = set(fac.get("rivals", []) or [])
        row: dict[str, str] = {}
        for other in factions:
            oid = str(other.get("id", ""))
            if oid == fid:
                row[oid] = "self"
            elif oid in allies and oid in rivals:
                row[oid] = "conflict"
            elif oid in allies:
                row[oid] = "ally"
            elif oid in rivals:
                row[oid] = "rival"
            else:
                row[oid] = "neutral"
        relation_matrix[fid] = row
    return {
        "title": str(world.get("title", "Untitled World")),
        "matched_event_count": len(filtered),
        "timeline": filtered,
        "relation_matrix": relation_matrix,
    }


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def export_lore_wiki(world: dict[str, Any], include_story: dict[str, Any] | None = None) -> dict[str, Any]:
    """Export a standalone zero-CDN HTML lore wiki and normalized JSON index."""
    title = str(world.get("title", "Lore Wiki"))
    subtitle = str(world.get("summary", "Interactive Worldbuilding Codex"))
    continuity = check_world_continuity(world)
    timeline = query_lore_timeline(world)["timeline"]
    factions = list(world.get("factions", []) or [])
    characters = list(world.get("characters", []) or [])
    locations = list(world.get("locations", []) or [])
    artifacts = list(world.get("artifacts", []) or [])

    def render_cards(items: list[dict[str, Any]], kind: str) -> str:
        if not items:
            return "<p class='empty'>No entries recorded.</p>"
        chunks: list[str] = []
        for item in items:
            name = _esc(item.get("name", item.get("title", item.get("id", "Unnamed"))))
            eid = _esc(item.get("id", ""))
            desc = _esc(item.get("summary", item.get("description", "")))
            meta_parts: list[str] = []
            if item.get("year") is not None:
                meta_parts.append(f"Year {_esc(item['year'])}")
            if item.get("birth_year") is not None or item.get("death_year") is not None:
                meta_parts.append(f"{_esc(item.get('birth_year', '?'))} - {_esc(item.get('death_year', 'alive'))}")
            if item.get("faction_id"):
                meta_parts.append(f"Faction: {_esc(item['faction_id'])}")
            if item.get("location_id"):
                meta_parts.append(f"Location: {_esc(item['location_id'])}")
            tags = " ".join(f"<span class='tag'>{_esc(t)}</span>" for t in (item.get("tags", []) or []))
            meta_html = f"<div class='meta'>{' · '.join(meta_parts)}</div>" if meta_parts else ""
            chunks.append(
                f"<article class='card' data-kind='{_esc(kind)}' data-search='{name.lower()} {eid.lower()} {desc.lower()}'>"
                f"<h3>{name} <code>{eid}</code></h3>{meta_html}<p>{desc}</p><div class='tags'>{tags}</div></article>"
            )
        return "\n".join(chunks)

    story_section = ""
    story_summary = None
    if include_story:
        story_summary = verify_branching_story(include_story)
        story_cards = render_cards(list(include_story.get("nodes", []) or []), "story")
        story_section = f"<section><h2>Branching Story Nodes</h2>{story_cards}</section>"

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)} — Lore Wiki</title>
<style>
  :root {{ --bg: #f6f4ef; --card: #fff; --ink: #1e242b; --muted: #5a6573; --accent: #2c5282; --border: #ddd6c9; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--ink); line-height: 1.55; }}
  header {{ background: #1e242b; color: #f6f4ef; padding: 2rem 1.5rem; }}
  header h1 {{ margin: 0 0 .35rem; font-size: 1.8rem; }}
  header p {{ margin: 0; color: #cbd5e1; }}
  main {{ max-width: 980px; margin: 0 auto; padding: 1.5rem; }}
  .toolbar {{ display: flex; gap: .75rem; flex-wrap: wrap; margin-bottom: 1.5rem; }}
  input[type=search] {{ flex: 1; min-width: 220px; padding: .55rem .75rem; border: 1px solid var(--border); border-radius: 6px; font-size: .95rem; }}
  .badge {{ display: inline-block; padding: .25rem .6rem; border-radius: 999px; background: #e2e8f0; font-size: .82rem; }}
  section {{ margin-bottom: 2rem; }}
  h2 {{ border-bottom: 2px solid var(--border); padding-bottom: .3rem; color: var(--accent); }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: .9rem 1.1rem; margin-bottom: .75rem; }}
  .card h3 {{ margin: 0 0 .25rem; font-size: 1.05rem; }}
  code {{ font-size: .8rem; color: var(--muted); background: #f1ede4; padding: .1rem .35rem; border-radius: 4px; }}
  .meta {{ font-size: .85rem; color: var(--muted); margin-bottom: .35rem; }}
  .tag {{ display: inline-block; font-size: .75rem; background: #edf2f7; color: #2d3748; padding: .1rem .45rem; border-radius: 4px; margin-right: .3rem; }}
  .empty {{ color: var(--muted); font-style: italic; }}
</style>
</head>
<body>
<header>
  <h1>{_esc(title)}</h1>
  <p>{_esc(subtitle)}</p>
</header>
<main>
  <div class="toolbar">
    <input id="wiki-search" type="search" placeholder="Search factions, characters, locations, events...">
    <span class="badge">Factions: {len(factions)}</span>
    <span class="badge">Characters: {len(characters)}</span>
    <span class="badge">Events: {len(timeline)}</span>
    <span class="badge">Continuity: {'OK' if continuity['valid'] else f"{continuity['counts']['errors']} error(s)"}</span>
  </div>
  <section><h2>Factions</h2>{render_cards(factions, 'faction')}</section>
  <section><h2>Characters</h2>{render_cards(characters, 'character')}</section>
  <section><h2>Locations</h2>{render_cards(locations, 'location')}</section>
  <section><h2>Chronological Timeline</h2>{render_cards(timeline, 'event')}</section>
  <section><h2>Artifacts</h2>{render_cards(artifacts, 'artifact')}</section>
  {story_section}
</main>
<script>
document.getElementById('wiki-search').addEventListener('input', function (ev) {{
  var q = ev.target.value.trim().toLowerCase();
  var cards = document.querySelectorAll('.card');
  for (var i = 0; i < cards.length; i++) {{
    var hay = cards[i].getAttribute('data-search') || '';
    cards[i].style.display = (!q || hay.indexOf(q) !== -1) ? '' : 'none';
  }}
}});
</script>
</body>
</html>"""

    json_index = {
        "title": title,
        "summary": subtitle,
        "continuity_summary": continuity["counts"],
        "story_summary": {
            "valid": story_summary["valid"],
            "node_count": story_summary["node_count"],
            "reachable_endings": story_summary["reachable_endings"],
        } if story_summary else None,
        "factions": [f.get("id") for f in factions],
        "characters": [c.get("id") for c in characters],
        "locations": [l.get("id") for l in locations],
        "events": [e.get("id") for e in timeline],
        "artifacts": [a.get("id") for a in artifacts],
    }
    return {
        "title": title,
        "zero_cdn": True,
        "html": html_doc,
        "json_index": json_index,
        "continuity_valid": continuity["valid"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding worldbuilding function."""
    args = arguments or {}
    if name == "check_world_continuity":
        return check_world_continuity(world=args["world"])
    if name == "verify_branching_story":
        return verify_branching_story(story=args["story"])
    if name == "query_lore_timeline":
        return query_lore_timeline(
            world=args["world"],
            year_from=args.get("year_from"),
            year_to=args.get("year_to"),
            faction_id=args.get("faction_id"),
            character_id=args.get("character_id"),
            location_id=args.get("location_id"),
            tag=args.get("tag"),
        )
    if name == "export_lore_wiki":
        return export_lore_wiki(
            world=args["world"],
            include_story=args.get("include_story"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive Worldbuilding & Lore Forge CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(ns.args)
    result = handle_tool_call(ns.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
