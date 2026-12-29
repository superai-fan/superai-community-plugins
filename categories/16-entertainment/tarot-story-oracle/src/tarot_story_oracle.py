"""Pure-Python deterministic creative writing card spread and narrative prompt oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-tarot-story-oracle"

# Original 22-card narrative archetype deck (fiction & brainstorming use only).
ARCHETYPE_DECK: tuple[dict[str, Any], ...] = (
    {"id": 0, "name_en": "The Wanderer", "name_zh": "行者", "theme": "origin", "upright": "leap into the unknown, naive curiosity", "inverted": "reckless drift, ignoring warnings"},
    {"id": 1, "name_en": "The Artificer", "name_zh": "匠师", "theme": "craft", "upright": "inventive mastery, turning theory into tool", "inverted": "hubris, fragile shortcut"},
    {"id": 2, "name_en": "The Archivist", "name_zh": "典藏官", "theme": "secret", "upright": "hidden memory, patient observation", "inverted": "withheld truth, paralytic secrecy"},
    {"id": 3, "name_en": "The Hearthkeeper", "name_zh": "守炉人", "theme": "growth", "upright": "shelter, nurturing alliance, living ecosystem", "inverted": "stifling comfort, overprotection"},
    {"id": 4, "name_en": "The Iron Steward", "name_zh": "铁律执政", "theme": "order", "upright": "discipline, clear charter, protective walls", "inverted": "rigid tyranny, brittle decree"},
    {"id": 5, "name_en": "The Oathbinder", "name_zh": "盟誓者", "theme": "tradition", "upright": "shared creed, mentor lineage, ritual trust", "inverted": "hollow dogma, broken vow"},
    {"id": 6, "name_en": "The Crossroads", "name_zh": "歧路", "theme": "choice", "upright": "pivotal partnership, aligned values", "inverted": "divided loyalty, irreversible split"},
    {"id": 7, "name_en": "The Vanguard", "name_zh": "先锋", "theme": "momentum", "upright": "decisive advance, disciplined drive", "inverted": "tunnel vision, collateral rush"},
    {"id": 8, "name_en": "The Tamer", "name_zh": "驯心者", "theme": "resolve", "upright": "quiet courage, steady compassion under threat", "inverted": "suppressed fear, volatile fatigue"},
    {"id": 9, "name_en": "The Lantern", "name_zh": "孤灯", "theme": "solitude", "upright": "hard-won insight, quiet withdrawal to think", "inverted": "alienation, lost compass"},
    {"id": 10, "name_en": "The Clockwork Wheel", "name_zh": "机轮", "theme": "reversal", "upright": "fortunate turn, sudden opportunity", "inverted": "debt coming due, stalled cycle"},
    {"id": 11, "name_en": "The Scales", "name_zh": "天秤", "theme": "truth", "upright": "fair reckoning, transparent consequence", "inverted": "skewed ledger, unacknowledged bias"},
    {"id": 12, "name_en": "The Suspended Mirror", "name_zh": "悬镜", "theme": "perspective", "upright": "strategic pause, inverted point of view", "inverted": "martyrdom trap, wasted delay"},
    {"id": 13, "name_en": "The Last Leaf", "name_zh": "残叶", "theme": "transition", "upright": "necessary ending, clearing ground for renewal", "inverted": "clinging to ghosts, fear of change"},
    {"id": 14, "name_en": "The Alchemist", "name_zh": "调和者", "theme": "balance", "upright": "blending opposites, measured compromise", "inverted": "volatile mix, unstable truce"},
    {"id": 15, "name_en": "The Gilded Cage", "name_zh": "金笼", "theme": "temptation", "upright": "irresistible bargain, shadowed ambition", "inverted": "breaking free from leverage, sudden clarity"},
    {"id": 16, "name_en": "The Falling Spire", "name_zh": "崩塔", "theme": "crisis", "upright": "shattered illusion, overdue collapse", "inverted": "narrow escape, smoldering aftershock"},
    {"id": 17, "name_en": "The Distant Beacon", "name_zh": "远星", "theme": "hope", "upright": "fragile promise, renewed horizon", "inverted": "mirage, misplaced faith"},
    {"id": 18, "name_en": "The Tide Mist", "name_zh": "潮雾", "theme": "illusion", "upright": "unreliable witness, shifting dreamscape", "inverted": "lifting fog, uncomfortable unmasking"},
    {"id": 19, "name_en": "The Noon Courtyard", "name_zh": "正午庭", "theme": "clarity", "upright": "open triumph, visible truth, warmth", "inverted": "blinding pride, temporary eclipse"},
    {"id": 20, "name_en": "The Echo Bell", "name_zh": "回响钟", "theme": "reckoning", "upright": "calling to account, second chance", "inverted": "ignored summons, lingering regret"},
    {"id": 21, "name_en": "The Atlas", "name_zh": "星图", "theme": "completion", "upright": "integrated journey, closing the circle", "inverted": "unfinished chapter, unreturned home"},
)

SPREADS: dict[str, list[dict[str, str]]] = {
    "three_card": [
        {"slot": "inciting_spark", "label_zh": "起势火花", "prompt": "What disrupts the ordinary world?"},
        {"slot": "rising_friction", "label_zh": "冲突升级", "prompt": "What complication forces a costly decision?"},
        {"slot": "turning_echo", "label_zh": "转折余波", "prompt": "What consequence reshapes the next chapter?"},
    ],
    "five_card": [
        {"slot": "protagonist_mask", "label_zh": "主角表象", "prompt": "How the protagonist presents themselves at first."},
        {"slot": "hidden_want", "label_zh": "隐秘渴望", "prompt": "What quietly drives their choices beneath the surface."},
        {"slot": "opposing_force", "label_zh": "阻碍力量", "prompt": "Who or what resists the goal with credible motive."},
        {"slot": "wild_card", "label_zh": "变数筹码", "prompt": "An unforeseen discovery or ally that tilts the board."},
        {"slot": "final_cost", "label_zh": "终局代价", "prompt": "What must be risked or surrendered to resolve the arc."},
    ],
    "hero_journey": [
        {"slot": "ordinary_world", "label_zh": "日常秩序", "prompt": "Baseline life and the quiet crack beneath it."},
        {"slot": "call_to_venture", "label_zh": "启程召唤", "prompt": "The event or message that refuses to be ignored."},
        {"slot": "threshold_trial", "label_zh": "跨越门槛", "prompt": "The first irreversible step into unfamiliar rules."},
        {"slot": "abyss_mirror", "label_zh": "至暗时刻", "prompt": "The crisis that strips away old illusions."},
        {"slot": "boon_discovered", "label_zh": "收获真知", "prompt": "The insight, artifact, or bond won in the trial."},
        {"slot": "return_changed", "label_zh": "蜕变归途", "prompt": "How the protagonist alters the home world upon return."},
    ],
    "conflict_web": [
        {"slot": "faction_a_drive", "label_zh": "甲方诉求", "prompt": "What the first faction wants urgently."},
        {"slot": "faction_b_drive", "label_zh": "乙方诉求", "prompt": "What the rival faction cannot yield."},
        {"slot": "contested_prize", "label_zh": "争夺焦点", "prompt": "The scarce resource, truth, or place binding both sides."},
        {"slot": "third_party_pivot", "label_zh": "第三方变量", "prompt": "The neutral broker or outsider holding quiet leverage."},
    ],
}

GENRE_PACKS: dict[str, dict[str, list[str]]] = {
    "general": {
        "settings": ["a coastal archive town", "an overnight sleeper train", "a hillside botanical conservatory", "a fading theater district"],
        "tropes": ["reluctant allies", "unreliable map", "borrowed identity", "ticking festival deadline", "missing heirloom letter"],
        "twists": ["the rival was protecting the same secret", "the message was sent years too early", "the key opens a prison rather than a vault", "victory creates the very rumor they feared"],
    },
    "sci-fi": {
        "settings": ["a tidal-locked relay station", "an abandoned seed vault in orbit", "a glacier-drilling survey rig", "a subterranean hydroponics ring"],
        "tropes": ["rogue navigation heuristic", "time-lagged distress beacon", "quarantined colony charter", "memory-compressed diplomat", "solar-flare blackout"],
        "twists": ["the distress call originated from their own future hull", "the station ecosystem is intentionally editing logs", "the treaty language mistranslated peace as surrender", "the spare android remembers an unrecorded crew member"],
    },
    "fantasy": {
        "settings": ["a bridge-city suspended over clouds", "a submerged bell-tower library", "an autumn market of glass lanterns", "a border fortress carved from basalt"],
        "tropes": ["broken bloodless oath", "nameless cartographer", "inherited debt to a river spirit", "stolen crown seal", "sleeping siege engine"],
        "twists": ["the prophecy describes the translator, not the heir", "the curse only stays lifted while enemies share a hearth", "the forged blade refuses to strike in self-defense", "the map updates itself whenever someone lies"],
    },
    "mystery": {
        "settings": ["a snowbound observatory hotel", "a seaside auction gallery", "an old printing press basement", "a botanical railway depot"],
        "tropes": ["locked reading room", "duplicate pocket watch", "redacted footnote", "alibi built on a delayed clock", "vanished understudy"],
        "twists": ["the witness orchestrated the first minor theft to expose the murder", "two unrelated suspects accidentally used the same exit", "the victim staged their own disappearance for one extra hour", "the missing page was blank ink revealed by steam"],
    },
    "cyberpunk": {
        "settings": ["a rain-slicked courier exchange", "an elevated neon night market", "a decommissioned server ferry", "a rooftop greenhouse above megablocks"],
        "tropes": ["burned data broker", "black-market firmware patch", "synthetic witness", "debt-locked courier rig", "ghost transit line"],
        "twists": ["the stolen ledger only holds apologies from erased executives", "the bounty was automatically triggered by a forgotten test script", "the fixer is paying both crews to stop an even worse merger", "the dead drop is live-broadcast inside a street-arcade leaderboard"],
    },
    "wuxia": {
        "settings": ["a misty bamboo ferry crossing", "a lantern-lit inn on the ridge", "a deserted sword-smithing valley", "a cliffside chess pavilion"],
        "tropes": ["half-torn martial manual", "debt of three saved lives", "disguised escort master", "poisoned banquet toast", "retired sect arbiter"],
        "twists": ["the missing half of the manual teaches how to undo the first half", "the masked challenger refuses to finish the duel for an old promise", "the forged plaque was left as a truce sign", "the innkeeper was once the arbiter who sealed the pass"],
    },
}

ARC_FLAWS = [
    ("hyper-independence", "learning to accept shared risk"),
    ("perfectionism", "embracing imperfect decisive action"),
    ("avoiding conflict", "naming hard truths aloud"),
    ("measuring worth by status", "valuing quiet integrity over applause"),
    ("clinging to past grievance", "choosing renewal over ledger-keeping"),
    ("over-trusting logic alone", "honoring intuition and human stakes"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "draw_story_spread",
        "description": "Draw a deterministic seeded narrative card spread for fiction brainstorming (not divination).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spread": {"type": "string", "enum": list(SPREADS.keys()), "description": "Spread layout (default three_card)."},
                "genre": {"type": "string", "enum": list(GENRE_PACKS.keys()), "description": "Genre flavoring pack (default general)."},
                "seed": {"type": ["integer", "string"], "description": "Optional seed for reproducible draws."},
                "prompt_context": {"type": "string", "description": "Optional premise or theme seed text."},
                "allow_inverted": {"type": "boolean", "description": "Allow inverted shadow-aspect interpretations (default true)."},
            },
        },
    },
    {
        "name": "combine_tropes",
        "description": "Generate creative story loglines by combining genre settings, tropes, and plot twists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "genre": {"type": "string", "enum": list(GENRE_PACKS.keys()), "description": "Genre pack (default general)."},
                "count": {"type": "integer", "description": "Number of story seeds to generate (1..6, default 3)."},
                "seed": {"type": ["integer", "string"], "description": "Optional deterministic seed."},
            },
        },
    },
    {
        "name": "build_character_arc",
        "description": "Build a structured character arc prompt card (want, need, flaw, catalyst, midpoint, climax).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "character_name": {"type": "string", "description": "Character name (default Protagonist)."},
                "genre": {"type": "string", "enum": list(GENRE_PACKS.keys()), "description": "Genre pack (default general)."},
                "seed": {"type": ["integer", "string"], "description": "Optional deterministic seed."},
            },
        },
    },
    {
        "name": "list_archetype_deck",
        "description": "List or filter the 22 bilingual narrative archetype cards by theme keyword.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "theme": {"type": "string", "description": "Optional theme substring filter."},
            },
        },
    },
]


def _make_rng(seed: int | str | None, salt: str = "") -> random.Random:
    if seed is None:
        return random.Random()
    if isinstance(seed, int) and not salt:
        return random.Random(seed)
    digest = hashlib.sha256(f"{seed}|{salt}".encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def _normalize_genre(genre: str) -> str:
    key = genre.strip().lower().replace("_", "-")
    if key not in GENRE_PACKS:
        raise ValueError(f"Unsupported genre {genre!r}. Choose from {sorted(GENRE_PACKS)}.")
    return key


def draw_story_spread(
    spread: str = "three_card",
    genre: str = "general",
    seed: int | str | None = None,
    prompt_context: str = "",
    allow_inverted: bool = True,
) -> dict[str, Any]:
    """Draw a reproducible creative-writing card spread for fiction planning."""
    spread_key = spread.strip().lower().replace("-", "_")
    if spread_key not in SPREADS:
        raise ValueError(f"Unsupported spread {spread!r}. Choose from {sorted(SPREADS)}.")
    genre_key = _normalize_genre(genre)
    rng = _make_rng(seed, salt=f"{spread_key}|{genre_key}|{prompt_context}")
    slots = SPREADS[spread_key]
    chosen_cards = rng.sample(list(ARCHETYPE_DECK), k=len(slots))
    pack = GENRE_PACKS[genre_key]
    setting = rng.choice(pack["settings"])
    twist = rng.choice(pack["twists"])
    drawn: list[dict[str, Any]] = []
    for slot_info, card in zip(slots, chosen_cards):
        inverted = allow_inverted and (rng.random() < 0.4)
        meaning = card["inverted"] if inverted else card["upright"]
        orientation = "shadow" if inverted else "aspect"
        drawn.append(
            {
                "slot": slot_info["slot"],
                "label_zh": slot_info["label_zh"],
                "slot_prompt": slot_info["prompt"],
                "card_id": card["id"],
                "card_name_en": card["name_en"],
                "card_name_zh": card["name_zh"],
                "theme": card["theme"],
                "orientation": orientation,
                "keywords": meaning,
                "writing_prompt": f"For {slot_info['slot']} ({slot_info['label_zh']}), explore '{card['name_en']}' [{orientation}]: {meaning}.",
            }
        )
    summary_beat = (
        f"In {setting}, {drawn[0]['card_name_en']} triggers the premise, "
        f"{drawn[-1]['card_name_en']} frames the resolution, and consider this twist: {twist}."
    )
    return {
        "purpose": "fiction_creative_writing_only",
        "spread": spread_key,
        "genre": genre_key,
        "seed": seed,
        "prompt_context": prompt_context,
        "setting_spark": setting,
        "twist_spark": twist,
        "cards": drawn,
        "story_seed": summary_beat,
    }


def combine_tropes(
    genre: str = "general",
    count: int = 3,
    seed: int | str | None = None,
) -> dict[str, Any]:
    """Generate creative writing loglines combining settings, tropes, and twists."""
    genre_key = _normalize_genre(genre)
    if count < 1 or count > 6:
        raise ValueError("count must be between 1 and 6.")
    rng = _make_rng(seed, salt=f"tropes|{genre_key}")
    pack = GENRE_PACKS[genre_key]
    ideas: list[dict[str, Any]] = []
    for idx in range(count):
        setting = rng.choice(pack["settings"])
        pair = rng.sample(pack["tropes"], k=2)
        twist = rng.choice(pack["twists"])
        card = rng.choice(list(ARCHETYPE_DECK))
        logline = (
            f"Set in {setting}, a story built on '{pair[0]}' and '{pair[1]}' "
            f"channels {card['name_en']} ({card['theme']}) until: {twist}."
        )
        ideas.append(
            {
                "index": idx + 1,
                "setting": setting,
                "tropes": pair,
                "archetype": card["name_en"],
                "archetype_zh": card["name_zh"],
                "twist": twist,
                "logline": logline,
            }
        )
    return {
        "purpose": "fiction_creative_writing_only",
        "genre": genre_key,
        "seed": seed,
        "count": len(ideas),
        "ideas": ideas,
    }


def build_character_arc(
    character_name: str = "Protagonist",
    genre: str = "general",
    seed: int | str | None = None,
) -> dict[str, Any]:
    """Construct a structured character arc outline using archetype cards and narrative beats."""
    clean_name = character_name.strip() or "Protagonist"
    genre_key = _normalize_genre(genre)
    rng = _make_rng(seed, salt=f"arc|{clean_name}|{genre_key}")
    pack = GENRE_PACKS[genre_key]
    want_card, need_card, climax_card = rng.sample(list(ARCHETYPE_DECK), k=3)
    flaw, growth = rng.choice(ARC_FLAWS)
    setting = rng.choice(pack["settings"])
    catalyst_trope = rng.choice(pack["tropes"])
    twist = rng.choice(pack["twists"])
    return {
        "purpose": "fiction_creative_writing_only",
        "character_name": clean_name,
        "genre": genre_key,
        "seed": seed,
        "home_setting": setting,
        "core_flaw": flaw,
        "growth_lesson": growth,
        "external_want": f"{want_card['name_en']} — {want_card['upright']}",
        "internal_need": f"{need_card['name_en']} — {need_card['upright']}",
        "beats": [
            {"stage": "setup", "prompt": f"Show {clean_name} in {setting} relying on '{flaw}'."},
            {"stage": "catalyst", "prompt": f"Introduce '{catalyst_trope}' forcing pursuit of {want_card['name_en']}."},
            {"stage": "midpoint_shift", "prompt": f"Reveal the twist: {twist}."},
            {"stage": "dark_night", "prompt": f"{clean_name}'s habit of '{flaw}' fails under the shadow of {need_card['name_en']} ({need_card['inverted']})."},
            {"stage": "climax_choice", "prompt": f"At {climax_card['name_en']}, {clean_name} chooses '{growth}' over old comfort."},
        ],
    }


def list_archetype_deck(theme: str | None = None) -> dict[str, Any]:
    """Return all 22 narrative archetype cards or filter them by theme keyword."""
    query = (theme or "").strip().lower()
    cards = [
        dict(card)
        for card in ARCHETYPE_DECK
        if not query
        or query in card["theme"].lower()
        or query in card["name_en"].lower()
        or query in card["name_zh"]
        or query in card["upright"].lower()
    ]
    return {
        "total_in_deck": len(ARCHETYPE_DECK),
        "matched": len(cards),
        "theme_filter": theme,
        "cards": cards,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding narrative prompt function."""
    args = arguments or {}
    if name == "draw_story_spread":
        return draw_story_spread(
            spread=str(args.get("spread", "three_card")),
            genre=str(args.get("genre", "general")),
            seed=args.get("seed"),
            prompt_context=str(args.get("prompt_context", "")),
            allow_inverted=bool(args.get("allow_inverted", True)),
        )
    if name == "combine_tropes":
        return combine_tropes(
            genre=str(args.get("genre", "general")),
            count=int(args.get("count", 3)),
            seed=args.get("seed"),
        )
    if name == "build_character_arc":
        return build_character_arc(
            character_name=str(args.get("character_name", "Protagonist")),
            genre=str(args.get("genre", "general")),
            seed=args.get("seed"),
        )
    if name == "list_archetype_deck":
        return list_archetype_deck(theme=args.get("theme"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Narrative Prompt & Spread Story Oracle CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
