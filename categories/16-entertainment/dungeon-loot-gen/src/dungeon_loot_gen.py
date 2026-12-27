"""Pure Python 3.12 stdlib seeded tabletop RPG encounter, treasure, and trap generator."""

from __future__ import annotations

import argparse
import html
import json
import random
from typing import Any

PLUGIN_ID = "superai-dungeon-loot-gen"

# Per-character XP thresholds for levels 1..10
XP_THRESHOLDS: dict[int, dict[str, int]] = {
    1: {"easy": 25, "medium": 50, "hard": 75, "deadly": 100},
    2: {"easy": 50, "medium": 100, "hard": 150, "deadly": 200},
    3: {"easy": 75, "medium": 150, "hard": 225, "deadly": 400},
    4: {"easy": 125, "medium": 250, "hard": 375, "deadly": 500},
    5: {"easy": 250, "medium": 500, "hard": 750, "deadly": 1100},
    6: {"easy": 300, "medium": 600, "hard": 900, "deadly": 1400},
    7: {"easy": 350, "medium": 750, "hard": 1100, "deadly": 1700},
    8: {"easy": 450, "medium": 900, "hard": 1400, "deadly": 2100},
    9: {"easy": 550, "medium": 1100, "hard": 1600, "deadly": 2400},
    10: {"easy": 600, "medium": 1200, "hard": 1900, "deadly": 2800},
}

CREATURES: list[dict[str, Any]] = [
    {"name": "Giant Rat", "cr": 0.125, "xp": 25, "role": "skirmisher", "biomes": ["dungeon", "crypt", "ruins"]},
    {"name": "Cave Beetle", "cr": 0.25, "xp": 50, "role": "brute", "biomes": ["cavern", "dungeon"]},
    {"name": "Goblin Scout", "cr": 0.25, "xp": 50, "role": "skirmisher", "biomes": ["forest", "cavern", "dungeon", "ruins"]},
    {"name": "Skeletal Guard", "cr": 0.25, "xp": 50, "role": "soldier", "biomes": ["crypt", "dungeon", "ruins"]},
    {"name": "Moss Wolf", "cr": 0.5, "xp": 100, "role": "skirmisher", "biomes": ["forest", "cavern"]},
    {"name": "Ash Zombie", "cr": 0.5, "xp": 100, "role": "brute", "biomes": ["crypt", "ruins"]},
    {"name": "Hobgoblin Lancer", "cr": 0.5, "xp": 100, "role": "soldier", "biomes": ["dungeon", "forest", "ruins"]},
    {"name": "Ghoul Stalker", "cr": 1.0, "xp": 200, "role": "skirmisher", "biomes": ["crypt", "cavern"]},
    {"name": "Animated Armor", "cr": 1.0, "xp": 200, "role": "soldier", "biomes": ["dungeon", "ruins", "crypt"]},
    {"name": "Thorn Dryad", "cr": 1.0, "xp": 200, "role": "caster", "biomes": ["forest"]},
    {"name": "Ogre Crusher", "cr": 2.0, "xp": 450, "role": "brute", "biomes": ["cavern", "forest", "dungeon"]},
    {"name": "Crypt Priest", "cr": 2.0, "xp": 450, "role": "caster", "biomes": ["crypt", "ruins"]},
    {"name": "Stone Gargoyle", "cr": 2.0, "xp": 450, "role": "soldier", "biomes": ["dungeon", "ruins", "crypt"]},
    {"name": "Shadow Hound", "cr": 3.0, "xp": 700, "role": "skirmisher", "biomes": ["crypt", "forest", "cavern"]},
    {"name": "Crystal Golem", "cr": 4.0, "xp": 1100, "role": "brute", "biomes": ["cavern", "ruins", "dungeon"]},
    {"name": "Wraith Captain", "cr": 5.0, "xp": 1800, "role": "leader", "biomes": ["crypt", "ruins"]},
    {"name": "Wyvern Hatchling", "cr": 5.0, "xp": 1800, "role": "brute", "biomes": ["cavern", "forest"]},
    {"name": "Rune Archon", "cr": 6.0, "xp": 2300, "role": "caster", "biomes": ["dungeon", "ruins"]},
]

GEMS: dict[int, list[tuple[str, int]]] = {
    1: [("Quartz", 10), ("Agate", 15), ("Azurite", 10), ("Obsidian", 15)],
    2: [("Jasper", 50), ("Moonstone", 50), ("Bloodstone", 50), ("Onyx", 60)],
    3: [("Amethyst", 100), ("Garnet", 100), ("Amber", 120), ("Coral", 100)],
    4: [("Sapphire", 500), ("Topaz", 500), ("Emerald", 600), ("Ruby Shard", 750)],
}

CONSUMABLES: dict[int, list[tuple[str, int]]] = {
    1: [("Healing Tonic", 50), ("Torch Oil Flask", 20), ("Antitoxin Vial", 40)],
    2: [("Greater Healing Tonic", 150), ("Scroll of Shield", 120), ("Smoke Bomb", 75)],
    3: [("Elixir of Swiftness", 350), ("Scroll of Fireball", 400), ("Purify Draught", 280)],
    4: [("Superior Healing Elixir", 700), ("Scroll of Teleport", 900), ("Phoenix Dust", 850)],
}

RELICS: dict[str, list[tuple[str, int]]] = {
    "common": [("Clockwork Compass", 50), ("Ever-Dry Cloak", 75), ("Chalk of Returning", 60)],
    "uncommon": [("Blade of Lanterns", 350), ("Boots of Quiet Steps", 400), ("Ring of Warmth", 320)],
    "rare": [("Aegis Buckler +2", 1800), ("Staff of Echoes", 2200), ("Crown of Sight", 1950)],
    "legendary": [("Sunfire Greatsword", 8500), ("Mantle of Starlight", 9200), ("Heart of the Vault", 12000)],
}

TRAP_TEMPLATES: list[dict[str, str]] = [
    {"name": "Spring Dart Wall", "trigger": "Pressure plate", "mechanism": "Hidden needle array"},
    {"name": "Swinging Scythe", "trigger": "Tripwire across doorway", "mechanism": "Ceiling pendulum blade"},
    {"name": "Pit of Spikes", "trigger": "Counterbalanced false tile", "mechanism": "Collapsing stone hatch"},
    {"name": "Frost Rune Glyph", "trigger": "Opening unlocked chest", "mechanism": "Inscribed arcane sigil"},
    {"name": "Poison Mist Vent", "trigger": "Turning wrong lever", "mechanism": "Pressurized brass ducts"},
    {"name": "Rolling Stone Sphere", "trigger": "Removing pedestal idol", "mechanism": "Sloped corridor release"},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_encounter",
        "description": "Generate a seeded biome-themed encounter balanced to party size, level, and difficulty XP budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "party_level": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "party_size": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard", "deadly"], "default": "medium"},
                "biome": {"type": "string", "enum": ["dungeon", "forest", "crypt", "cavern", "ruins"], "default": "dungeon"},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "roll_treasure",
        "description": "Roll a seeded CR-tiered treasure hoard of coins, gems, consumables, and relics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "challenge_level": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "hoard": {"type": "boolean", "default": True},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "generate_trap",
        "description": "Generate a level-scaled mechanical or arcane trap with DCs and damage dice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "party_level": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "severity": {"type": "string", "enum": ["setback", "dangerous", "deadly"], "default": "dangerous"},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "export_gm_card",
        "description": "Generate a standalone zero-CDN HTML and Markdown GM reference card combining encounter, loot, and trap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "party_level": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                "party_size": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard", "deadly"], "default": "medium"},
                "biome": {"type": "string", "enum": ["dungeon", "forest", "crypt", "cavern", "ruins"], "default": "dungeon"},
                "include_trap": {"type": "boolean", "default": True},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _xp_multiplier(count: int) -> float:
    if count <= 1:
        return 1.0
    if count == 2:
        return 1.5
    if count <= 6:
        return 2.0
    if count <= 10:
        return 2.5
    return 3.0


def _tier_for_level(level: int) -> int:
    if level <= 2:
        return 1
    if level <= 4:
        return 2
    if level <= 7:
        return 3
    return 4


def generate_encounter(
    party_level: int = 3,
    party_size: int = 4,
    difficulty: str = "medium",
    biome: str = "dungeon",
    seed: int = 42,
) -> dict[str, Any]:
    """Build a deterministic combat encounter within the party XP budget."""
    if not (1 <= party_level <= 10):
        raise ValueError("party_level must be between 1 and 10.")
    if not (1 <= party_size <= 8):
        raise ValueError("party_size must be between 1 and 8.")
    if difficulty not in {"easy", "medium", "hard", "deadly"}:
        raise ValueError("difficulty must be easy, medium, hard, or deadly.")
    if biome not in {"dungeon", "forest", "crypt", "cavern", "ruins"}:
        raise ValueError("Unsupported biome.")

    rng = random.Random(seed)
    target_budget = XP_THRESHOLDS[party_level][difficulty] * party_size
    pool = [c for c in CREATURES if biome in c["biomes"] and c["xp"] <= target_budget]
    if not pool:
        pool = [min(CREATURES, key=lambda c: c["xp"])]

    roster: dict[str, dict[str, Any]] = {}
    raw_xp = 0
    count = 0
    for _ in range(10):
        affordable = [
            c for c in pool
            if (raw_xp + c["xp"]) * _xp_multiplier(count + 1) <= target_budget * 1.15
        ]
        if not affordable:
            break
        choice = rng.choice(affordable)
        entry = roster.setdefault(
            choice["name"],
            {"name": choice["name"], "cr": choice["cr"], "role": choice["role"], "xp_each": choice["xp"], "count": 0},
        )
        entry["count"] += 1
        raw_xp += choice["xp"]
        count += 1
        if raw_xp * _xp_multiplier(count) >= target_budget * 0.85:
            break

    if count == 0:
        pick = min(pool, key=lambda c: c["xp"])
        roster[pick["name"]] = {
            "name": pick["name"], "cr": pick["cr"], "role": pick["role"], "xp_each": pick["xp"], "count": 1
        }
        raw_xp = pick["xp"]
        count = 1

    mult = _xp_multiplier(count)
    adjusted_xp = int(round(raw_xp * mult))
    return {
        "seed": seed,
        "biome": biome,
        "difficulty": difficulty,
        "party_level": party_level,
        "party_size": party_size,
        "target_xp_budget": target_budget,
        "raw_xp": raw_xp,
        "group_multiplier": mult,
        "adjusted_xp": adjusted_xp,
        "total_monsters": count,
        "monsters": sorted(roster.values(), key=lambda m: (-m["cr"], m["name"])),
    }


def _weighted_rarity(rng: random.Random, tier: int) -> str:
    weights = {
        1: [("common", 70), ("uncommon", 27), ("rare", 3)],
        2: [("common", 45), ("uncommon", 40), ("rare", 14), ("legendary", 1)],
        3: [("common", 20), ("uncommon", 45), ("rare", 28), ("legendary", 7)],
        4: [("uncommon", 30), ("rare", 48), ("legendary", 22)],
    }[tier]
    labels = [w[0] for w in weights]
    probs = [w[1] for w in weights]
    return rng.choices(labels, weights=probs, k=1)[0]


def roll_treasure(
    challenge_level: int = 3,
    hoard: bool = True,
    seed: int = 42,
) -> dict[str, Any]:
    """Roll a reproducible tier-scaled treasure hoard or pocket drop."""
    if not (1 <= challenge_level <= 10):
        raise ValueError("challenge_level must be between 1 and 10.")
    rng = random.Random(seed)
    tier = _tier_for_level(challenge_level)
    scale = 1.0 if hoard else 0.25

    gp = int(rng.randint(25, 80) * (tier ** 2) * scale)
    sp = int(rng.randint(40, 140) * tier * scale)
    cp = int(rng.randint(50, 200) * scale)

    gems_out = []
    if hoard:
        for _ in range(rng.randint(1, 2 + tier)):
            gname, gval = rng.choice(GEMS[tier])
            gems_out.append({"name": gname, "value_gp": gval})

    consumables_out = []
    for _ in range(rng.randint(1, 2) if hoard else 1):
        cname, cval = rng.choice(CONSUMABLES[tier])
        consumables_out.append({"name": cname, "value_gp": cval})

    relics_out = []
    if hoard:
        relic_rolls = 1 if tier <= 2 else rng.randint(1, 2)
        for _ in range(relic_rolls):
            rarity = _weighted_rarity(rng, tier)
            rname, rval = rng.choice(RELICS[rarity])
            relics_out.append({"name": rname, "rarity": rarity, "value_gp": rval})

    coin_gp = round(gp + sp / 10 + cp / 100, 2)
    items_gp = sum(x["value_gp"] for x in gems_out + consumables_out + relics_out)
    return {
        "seed": seed,
        "challenge_level": challenge_level,
        "tier": tier,
        "hoard": hoard,
        "coins": {"gp": gp, "sp": sp, "cp": cp},
        "gems": gems_out,
        "consumables": consumables_out,
        "relics": relics_out,
        "total_value_gp": round(coin_gp + items_gp, 2),
    }


def generate_trap(
    party_level: int = 3,
    severity: str = "dangerous",
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a trap matched to party level and severity tier."""
    if not (1 <= party_level <= 10):
        raise ValueError("party_level must be between 1 and 10.")
    if severity not in {"setback", "dangerous", "deadly"}:
        raise ValueError("severity must be setback, dangerous, or deadly.")
    rng = random.Random(seed)
    tpl = rng.choice(TRAP_TEMPLATES)
    tier = _tier_for_level(party_level)
    base_dc = {"setback": 10, "dangerous": 13, "deadly": 16}[severity]
    dc = base_dc + tier
    dice_count = {"setback": 1, "dangerous": 2, "deadly": 4}[severity] * tier
    die_size = 6 if severity == "setback" else (8 if severity == "dangerous" else 10)
    avg_dmg = int(round(dice_count * (die_size + 1) / 2))
    return {
        "seed": seed,
        "name": tpl["name"],
        "severity": severity,
        "party_level": party_level,
        "trigger": tpl["trigger"],
        "mechanism": tpl["mechanism"],
        "detect_dc": dc,
        "disarm_dc": dc + 1,
        "save_dc": dc,
        "damage_dice": f"{dice_count}d{die_size}",
        "avg_damage": avg_dmg,
    }


def export_gm_card(
    party_level: int = 3,
    party_size: int = 4,
    difficulty: str = "medium",
    biome: str = "dungeon",
    include_trap: bool = True,
    seed: int = 42,
) -> dict[str, Any]:
    """Export a zero-CDN HTML and Markdown GM reference card."""
    enc = generate_encounter(party_level, party_size, difficulty, biome, seed=seed)
    loot = roll_treasure(party_level, hoard=True, seed=seed + 101)
    trap = generate_trap(party_level, severity="dangerous", seed=seed + 202) if include_trap else None

    md_lines = [
        f"# GM Card — {biome.title()} ({difficulty.title()}, Lv.{party_level} x{party_size})",
        f"- **Seed**: `{seed}` | **Adjusted XP**: `{enc['adjusted_xp']}` / `{enc['target_xp_budget']}`",
        "## Monsters",
    ]
    for m in enc["monsters"]:
        md_lines.append(f"- {m['count']}x **{m['name']}** (CR {m['cr']}, {m['role']}, {m['xp_each']} XP each)")
    md_lines.append(f"## Treasure (~{loot['total_value_gp']} gp)")
    md_lines.append(f"- Coins: {loot['coins']['gp']} gp, {loot['coins']['sp']} sp, {loot['coins']['cp']} cp")
    for item in loot["relics"]:
        md_lines.append(f"- Relic [{item['rarity']}]: **{item['name']}** ({item['value_gp']} gp)")
    if trap:
        md_lines.extend([
            "## Trap Hazard",
            f"- **{trap['name']}** ({trap['severity']}) — Trigger: {trap['trigger']}, "
            f"Detect/Disarm DC {trap['detect_dc']}/{trap['disarm_dc']}, Damage `{trap['damage_dice']}`",
        ])

    monster_items = "".join(
        f"<li>{m['count']}x <strong>{html.escape(m['name'])}</strong> "
        f"(CR {m['cr']}, {html.escape(m['role'])})</li>"
        for m in enc["monsters"]
    )
    relic_items = "".join(
        f"<li>[{html.escape(r['rarity'])}] {html.escape(r['name'])} ({r['value_gp']} gp)</li>"
        for r in loot["relics"]
    ) or "<li>None</li>"
    trap_html = (
        f"<section><h3>Trap Hazard</h3><p><strong>{html.escape(trap['name'])}</strong> "
        f"({html.escape(trap['severity'])}) — Trigger: {html.escape(trap['trigger'])}, "
        f"DC {trap['detect_dc']}/{trap['disarm_dc']}, Damage {html.escape(trap['damage_dice'])}</p></section>"
        if trap
        else ""
    )
    card_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>GM Card - {html.escape(biome.title())}</title>"
        "<style>body{font-family:sans-serif;background:#111827;color:#f9fafb;padding:24px;}"
        ".card{max-width:680px;margin:auto;background:#1f2937;border:1px solid #374151;border-radius:12px;padding:20px;}"
        "h1{margin-top:0;font-size:20px;color:#fbbf24;}h3{margin-bottom:6px;color:#93c5fd;}"
        "ul{margin-top:4px;}</style></head><body><article class='card'>"
        f"<h1>{html.escape(biome.title())} Encounter Card (Lv.{party_level} x{party_size}, {html.escape(difficulty)})</h1>"
        f"<p>Seed: {seed} | Adjusted XP: {enc['adjusted_xp']} / {enc['target_xp_budget']}</p>"
        f"<section><h3>Monsters</h3><ul>{monster_items}</ul></section>"
        f"<section><h3>Treasure (~{loot['total_value_gp']} gp)</h3>"
        f"<p>Coins: {loot['coins']['gp']} gp, {loot['coins']['sp']} sp, {loot['coins']['cp']} cp</p>"
        f"<ul>{relic_items}</ul></section>{trap_html}</article></body></html>"
    )
    return {
        "seed": seed,
        "encounter": enc,
        "treasure": loot,
        "trap": trap,
        "markdown": "\n".join(md_lines),
        "html": card_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_encounter":
        return generate_encounter(**args)
    if name == "roll_treasure":
        return roll_treasure(**args)
    if name == "generate_trap":
        return generate_trap(**args)
    if name == "export_gm_card":
        return export_gm_card(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seeded Tabletop Encounter & Treasure Kit CLI")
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
