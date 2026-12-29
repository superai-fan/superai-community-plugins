"""Pure Python 3.12 stdlib plot-twist blueprint generator and foreshadowing auditor."""

from __future__ import annotations

import argparse
import html
import json
import random
from typing import Any

PLUGIN_ID = "superai-story-plot-twist"

ARCHETYPES: dict[str, dict[str, Any]] = {
    "betrayal": {
        "name": "Trusted Ally Betrayal",
        "setup": "Establish shared sacrifice and unquestioned loyalty early in Act 1.",
        "clue_templates": [
            "Ally subtly steers the team away from one key witness",
            "Ally knows an unshared detail before it is announced",
            "Minor supply or cipher mismatch traces to ally's shift",
        ],
        "red_herring": "A loud rival with an obvious grudge draws early suspicion.",
        "reveal": "The trusted ally orchestrated the crisis to secure their hidden goal.",
        "aftermath": "Protagonist must finish Act 3 without relying on their former anchor.",
    },
    "false_mentor": {
        "name": "False Mentor Guidance",
        "setup": "Mentor trains the hero toward a noble-sounding quest.",
        "clue_templates": [
            "Mentor skips one historical chapter or forbids a specific archive",
            "Opponents treat the hero as a pawn rather than a leader",
            "Mentor's trophy matches an ancient seal on the target",
        ],
        "red_herring": "The antagonist blames a distant council to obscure the mentor's hand.",
        "reveal": "Every lesson shaped the hero to unlock the mentor's true prize.",
        "aftermath": "Hero reinterprets every core skill to invert the mentor's design.",
    },
    "unreliable_narrator": {
        "name": "Unreliable Narrator Shift",
        "setup": "Present a confident first-person account with crisp timelines.",
        "clue_templates": [
            "Two bystanders react slightly strangely to an apparently routine remark",
            "A date, mirror, or receipt contradicts the narrator's memory by one step",
            "Narrator omits a specific 20-minute gap using casual phrasing",
        ],
        "red_herring": "Stress and sleep deprivation seem to explain minor slips.",
        "reveal": "Key memories were selectively reshaped to hide the narrator's own act.",
        "aftermath": "Reader mentally replays prior scenes under the true framing.",
    },
    "macguffin_inversion": {
        "name": "MacGuffin Purpose Inversion",
        "setup": "Both sides race to claim or destroy a legendary object.",
        "clue_templates": [
            "Engravings on the artifact face inward rather than outward",
            "Earlier attempts to move it triggered defensive rather than offensive cues",
            "Old warning rhymes reverse subject and object when translated literally",
        ],
        "red_herring": "Incomplete scholar notes call the artifact a weapon of conquest.",
        "reveal": "The prize is actually a seal, key, or beacon doing the opposite job.",
        "aftermath": "Winning the race suddenly creates the true Act 3 danger.",
    },
    "hidden_identity": {
        "name": "Concealed Lineage or Alias",
        "setup": "Two seemingly unrelated characters share complementary quirks.",
        "clue_templates": [
            "Unusual phrase, scar, or left-handed habit appears in both scenes",
            "A sealed record lists an alias matching an old hometown",
            "Security systems or animals recognize the stranger unexpectedly",
        ],
        "red_herring": "A forged letter points toward an obvious decoy heir.",
        "reveal": "The ordinary outsider is the missing figure everyone hunted.",
        "aftermath": "Stakes shift from external survival to personal responsibility.",
    },
    "time_loop": {
        "name": "Chronology / Loop Inversion",
        "setup": "Parallel events appear strictly sequential across chapters.",
        "clue_templates": [
            "Seasonal foliage or weather briefly mismatches the assumed week",
            "A scratched mark already exists before the scene that supposedly made it",
            "A character references a future outcome as old news",
        ],
        "red_herring": "Two separate copycat incidents appear to be escalating.",
        "reveal": "Two timelines actually overlap—or the prologue happens last.",
        "aftermath": "The hero breaks the cycle by refusing the original trigger action.",
    },
    "pyrrhic_victory": {
        "name": "Pyrrhic Victory Reframe",
        "setup": "A bold plan promises a decisive triumph against long odds.",
        "clue_templates": [
            "Opponent concedes critical ground suspiciously fast",
            "Cost estimates omit one non-renewable resource or alliance",
            "Allies warn about what fills the vacuum once the target falls",
        ],
        "red_herring": "Celebrate the midpoint win as proof the tactic is unbeatable.",
        "reveal": "Succeeding destroys the very safeguard keeping a larger threat at bay.",
        "aftermath": "Hero must salvage humanity over glory in the finale.",
    },
    "reverse_motive": {
        "name": "Inverted Antagonist Motive",
        "setup": "Frame the villain's actions as ruthless ambition or malice.",
        "clue_templates": [
            "Villain consistently spares bystanders when brutality would be faster",
            "Stolen items lack resale value but share containment traits",
            "A private diary fragment reveals dread rather than triumph",
        ],
        "red_herring": "Public propaganda exaggerates the villain's cruelty.",
        "reveal": "The villain was preventing a worse catastrophe by extreme means.",
        "aftermath": "Hero negotiates a tense alliance to solve the root threat ethically.",
    },
}

GENRE_FLAVOR: dict[str, dict[str, Any]] = {
    "mystery": {"setting": "harbor town manor", "roles": ["Detective", "Archivist", "Heir", "Coroner"], "token": "ledger"},
    "fantasy": {"setting": "obsidian citadel", "roles": ["Ranger", "Chronicler", "High Mage", "Smith"], "token": "signet"},
    "scifi": {"setting": "orbital relay station", "roles": ["Pilot", "Systems Analyst", "Commander", "Botanist"], "token": "blackbox"},
    "thriller": {"setting": "diplomatic summit", "roles": ["Courier", "Attaché", "Security Lead", "Translator"], "token": "cipher key"},
    "drama": {"setting": "family conservatory", "roles": ["Violinist", "Curator", "Patron", "Sibling"], "token": "unsent letter"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_twist_archetypes",
        "description": "List all eight plot-twist archetypes with setup and reveal templates.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_twist_blueprint",
        "description": "Generate a deterministic multi-act plot-twist blueprint for a chosen genre and archetype.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "genre": {"type": "string", "enum": ["mystery", "fantasy", "scifi", "thriller", "drama"], "default": "mystery"},
                "archetype": {"type": "string"},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "audit_foreshadowing",
        "description": "Audit clue-to-reveal mappings for unearned twists, orphan clues, and act-spacing balance.",
        "inputSchema": {
            "type": "object",
            "required": ["clues", "reveals"],
            "properties": {
                "clues": {"type": "array", "items": {"type": "object"}},
                "reveals": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "export_twist_card",
        "description": "Export a standalone zero-CDN HTML and Markdown twist planning card.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "genre": {"type": "string", "enum": ["mystery", "fantasy", "scifi", "thriller", "drama"], "default": "mystery"},
                "archetype": {"type": "string"},
                "seed": {"type": "integer", "default": 42},
                "title": {"type": "string"},
            },
        },
    },
]


def list_twist_archetypes() -> dict[str, Any]:
    """Return catalog of built-in twist archetypes."""
    return {
        "archetype_count": len(ARCHETYPES),
        "genres": sorted(GENRE_FLAVOR.keys()),
        "archetypes": [
            {
                "id": k,
                "name": v["name"],
                "clue_count": len(v["clue_templates"]),
                "reveal": v["reveal"],
            }
            for k, v in ARCHETYPES.items()
        ],
    }


def generate_twist_blueprint(
    genre: str = "mystery",
    archetype: str | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a reproducible three-act twist blueprint."""
    g_key = genre.strip().lower()
    if g_key not in GENRE_FLAVOR:
        raise ValueError(f"Unknown genre {genre!r}. Valid: {sorted(GENRE_FLAVOR)}.")
    rng = random.Random(seed)
    a_key = (archetype.strip().lower() if archetype else rng.choice(sorted(ARCHETYPES.keys())))
    if a_key not in ARCHETYPES:
        raise ValueError(f"Unknown archetype {archetype!r}. Valid: {sorted(ARCHETYPES)}.")

    arch = ARCHETYPES[a_key]
    flav = GENRE_FLAVOR[g_key]
    roles = list(flav["roles"])
    rng.shuffle(roles)
    protagonist, focal_suspect, decoy = roles[0], roles[1], roles[2]
    clues = [
        {"id": f"c{i + 1}", "act": 1 if i == 0 else 2, "detail": text, "involves": flav["token"] if i == 1 else focal_suspect}
        for i, text in enumerate(arch["clue_templates"])
    ]
    return {
        "seed": seed,
        "genre": g_key,
        "archetype": a_key,
        "title": arch["name"],
        "setting": flav["setting"],
        "cast": {
            "protagonist": protagonist,
            "twist_subject": focal_suspect,
            "red_herring_decoy": decoy,
        },
        "key_prop": flav["token"],
        "act_1_setup": arch["setup"],
        "clues": clues,
        "red_herring": arch["red_herring"],
        "act_3_reveal": arch["reveal"],
        "aftermath": arch["aftermath"],
    }


def audit_foreshadowing(
    clues: list[dict[str, Any]],
    reveals: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check clue-to-reveal coverage, unearned twists, orphan clues, and act spacing."""
    if not isinstance(clues, list) or not isinstance(reveals, list):
        raise ValueError("clues and reveals must be lists.")
    clue_map: dict[str, dict[str, Any]] = {}
    for idx, c in enumerate(clues):
        cid = str(c.get("id") or f"clue_{idx + 1}")
        clue_map[cid] = {
            "id": cid,
            "act": int(c.get("act", 1)),
            "scene": int(c.get("scene", idx + 1)),
            "label": str(c.get("label") or c.get("detail") or cid),
        }

    referenced: set[str] = set()
    unearned: list[dict[str, Any]] = []
    missing_refs: list[dict[str, Any]] = []
    late_clues: list[dict[str, Any]] = []
    reveal_reports: list[dict[str, Any]] = []

    for r_idx, rev in enumerate(reveals):
        rid = str(rev.get("id") or f"reveal_{r_idx + 1}")
        r_act = int(rev.get("act", 3))
        r_scene = int(rev.get("scene", 99))
        clue_ids = [str(cid) for cid in (rev.get("clue_ids") or [])]
        valid_ids = [cid for cid in clue_ids if cid in clue_map]
        bad_ids = [cid for cid in clue_ids if cid not in clue_map]
        referenced.update(valid_ids)
        if bad_ids:
            missing_refs.append({"reveal": rid, "missing_clue_ids": bad_ids})
        if len(valid_ids) < 2:
            unearned.append({"reveal": rid, "valid_clue_count": len(valid_ids), "minimum_recommended": 2})
        prior_acts = {clue_map[cid]["act"] for cid in valid_ids}
        for cid in valid_ids:
            cl = clue_map[cid]
            if cl["act"] > r_act or (cl["act"] == r_act and cl["scene"] >= r_scene):
                late_clues.append({"reveal": rid, "clue": cid, "clue_act": cl["act"], "reveal_act": r_act})
        reveal_reports.append({
            "reveal": rid,
            "act": r_act,
            "clue_count": len(valid_ids),
            "spans_earlier_act": any(a < r_act for a in prior_acts),
            "fair_play_status": "fair" if (len(valid_ids) >= 2 and any(a < r_act for a in prior_acts)) else "needs_setup",
        })

    orphans = sorted(set(clue_map.keys()) - referenced)
    penalty = len(unearned) * 25 + len(missing_refs) * 20 + len(late_clues) * 15 + len(orphans) * 8
    fairness_score = max(0, 100 - penalty)
    return {
        "clue_count": len(clue_map),
        "reveal_count": len(reveals),
        "fairness_score": fairness_score,
        "ready": fairness_score >= 75 and not unearned and not missing_refs and not late_clues,
        "unearned_reveals": unearned,
        "orphan_clues": orphans,
        "missing_clue_refs": missing_refs,
        "late_clues": late_clues,
        "reveals": reveal_reports,
    }


def export_twist_card(
    genre: str = "mystery",
    archetype: str | None = None,
    seed: int = 42,
    title: str | None = None,
) -> dict[str, Any]:
    """Export a standalone zero-CDN HTML and Markdown twist planning card."""
    bp = generate_twist_blueprint(genre=genre, archetype=archetype, seed=seed)
    heading = title or f"{bp['title']} ({bp['genre'].title()})"
    clue_md = "\n".join(f"- `[Act {c['act']}]` **{c['id']}**: {c['detail']}" for c in bp["clues"])
    md = "\n".join([
        f"# {heading}",
        f"- **Seed**: `{seed}` | **Setting**: {bp['setting']} | **Key Prop**: `{bp['key_prop']}`",
        f"- **Cast**: Protagonist `{bp['cast']['protagonist']}`, Twist `{bp['cast']['twist_subject']}`, Decoy `{bp['cast']['red_herring_decoy']}`",
        f"## Act 1 Setup\n{bp['act_1_setup']}",
        f"## Planted Clues\n{clue_md}",
        f"## Red Herring\n{bp['red_herring']}",
        f"## Act 3 Reveal\n{bp['act_3_reveal']}",
        f"## Aftermath\n{bp['aftermath']}",
    ])

    clue_li = "".join(
        f"<li><strong>[Act {c['act']}] {html.escape(c['id'])}</strong>: {html.escape(c['detail'])}</li>"
        for c in bp["clues"]
    )
    card_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{html.escape(heading)}</title>"
        "<style>body{font-family:sans-serif;background:#111827;color:#f3f4f6;padding:24px;}"
        ".card{max-width:680px;margin:auto;background:#1f2937;border:1px solid #374151;border-radius:12px;padding:20px;}"
        "h1{margin-top:0;color:#fbbf24;font-size:20px;}h3{color:#93c5fd;margin-bottom:4px;}</style></head>"
        f"<body><article class='card'><h1>{html.escape(heading)}</h1>"
        f"<p>Setting: {html.escape(bp['setting'])} | Prop: {html.escape(bp['key_prop'])} | Seed: {seed}</p>"
        f"<h3>Act 1 Setup</h3><p>{html.escape(bp['act_1_setup'])}</p>"
        f"<h3>Planted Clues</h3><ul>{clue_li}</ul>"
        f"<h3>Red Herring</h3><p>{html.escape(bp['red_herring'])}</p>"
        f"<h3>Act 3 Reveal</h3><p>{html.escape(bp['act_3_reveal'])}</p>"
        f"<h3>Aftermath</h3><p>{html.escape(bp['aftermath'])}</p></article></body></html>"
    )
    return {"seed": seed, "blueprint": bp, "markdown": md, "html": card_html}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "list_twist_archetypes":
        return list_twist_archetypes()
    if name == "generate_twist_blueprint":
        return generate_twist_blueprint(**args)
    if name == "audit_foreshadowing":
        return audit_foreshadowing(**args)
    if name == "export_twist_card":
        return export_twist_card(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot-Twist & Foreshadowing Audit Forge CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
