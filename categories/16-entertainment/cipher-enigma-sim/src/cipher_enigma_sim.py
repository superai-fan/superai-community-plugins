"""Pure Python 3.12 stdlib educational 3-rotor Enigma M3 machine simulator."""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-cipher-enigma-sim"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

ROTORS: dict[str, dict[str, Any]] = {
    "I": {"wiring": "EKMFLGDQVZNTOWYHXUSPAIBRCJ", "notch": "Q", "year": 1930},
    "II": {"wiring": "AJDKSIRUXBLHWTMCQGZNPYFVOE", "notch": "E", "year": 1930},
    "III": {"wiring": "BDFHJLCPRTXVZNYEIWGAKMUSQO", "notch": "V", "year": 1930},
    "IV": {"wiring": "ESOVPZJAYQUIRHXLNFTGKDCMWB", "notch": "J", "year": 1938},
    "V": {"wiring": "VZBRGITYUPSDNHLXAWMJQOFECK", "notch": "Z", "year": 1938},
}

REFLECTORS: dict[str, dict[str, Any]] = {
    "UKW-B": {"wiring": "YRUHQSLDPXNGOKMIEBFZCWVJAT", "year": 1937},
    "UKW-C": {"wiring": "FVPJIAOYEDRZXWGCTKUQSBNMHL", "year": 1940},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_hardware",
        "description": "List historical Enigma rotors I-V and reflectors UKW-B/UKW-C with permutation and involution checks.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "run_enigma",
        "description": "Transform text through a 3-rotor Enigma M3 simulator with plugboard, ring settings, and optional trace.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string"},
                "rotors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["I", "II", "III"],
                },
                "reflector": {"type": "string", "default": "UKW-B"},
                "rings": {"type": "string", "default": "AAA"},
                "positions": {"type": "string", "default": "AAA"},
                "plugboard": {"type": "array", "items": {"type": "string"}, "default": []},
                "preserve_non_alpha": {"type": "boolean", "default": True},
                "trace_steps": {"type": "boolean", "default": False},
                "group_size": {"type": "integer", "minimum": 0, "maximum": 10, "default": 0},
            },
        },
    },
    {
        "name": "verify_reciprocity",
        "description": "Verify E(E(m)) == m, absence of self-encryption, and double-stepping events for a message.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string"},
                "rotors": {"type": "array", "items": {"type": "string"}, "default": ["I", "II", "III"]},
                "reflector": {"type": "string", "default": "UKW-B"},
                "rings": {"type": "string", "default": "AAA"},
                "positions": {"type": "string", "default": "AAA"},
                "plugboard": {"type": "array", "items": {"type": "string"}, "default": []},
            },
        },
    },
    {
        "name": "compare_settings",
        "description": "Compare ciphertext divergence (Hamming distance & IoC) across small rotor, ring, and plugboard perturbations.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string"},
                "rotors": {"type": "array", "items": {"type": "string"}, "default": ["I", "II", "III"]},
                "reflector": {"type": "string", "default": "UKW-B"},
                "rings": {"type": "string", "default": "AAA"},
                "positions": {"type": "string", "default": "AAA"},
                "plugboard": {"type": "array", "items": {"type": "string"}, "default": []},
            },
        },
    },
]


def _char_to_idx(ch: str) -> int:
    idx = ord(ch.upper()) - ord("A")
    if not (0 <= idx < 26):
        raise ValueError(f"Expected ASCII letter A-Z, got {ch!r}.")
    return idx


def _idx_to_char(idx: int) -> str:
    return ALPHABET[idx % 26]


def _build_inverse(wiring: str) -> list[int]:
    inv = [0] * 26
    for i, ch in enumerate(wiring):
        inv[_char_to_idx(ch)] = i
    return inv


def _build_forward(wiring: str) -> list[int]:
    return [_char_to_idx(ch) for ch in wiring]


def _parse_triplet(value: str | list[Any], label: str) -> list[int]:
    if isinstance(value, str):
        cleaned = value.strip().upper()
        if len(cleaned) != 3 or not all("A" <= ch <= "Z" for ch in cleaned):
            raise ValueError(f"{label} must be 3 letters A-Z (e.g. 'AAA'), got {value!r}.")
        return [_char_to_idx(ch) for ch in cleaned]
    if isinstance(value, list) and len(value) == 3:
        out: list[int] = []
        for item in value:
            if isinstance(item, int) and not isinstance(item, bool):
                if not (0 <= item < 26):
                    raise ValueError(f"{label} integer values must be 0..25.")
                out.append(item)
            elif isinstance(item, str) and len(item) == 1:
                out.append(_char_to_idx(item))
            else:
                raise ValueError(f"Invalid {label} element: {item!r}.")
        return out
    raise ValueError(f"{label} must be a 3-letter string or length-3 list.")


def _build_plugboard(pairs: list[str] | None) -> tuple[list[int], list[str]]:
    mapping = list(range(26))
    used: set[str] = set()
    normalized: list[str] = []
    for raw in pairs or []:
        pair = raw.strip().upper().replace("-", "").replace(" ", "")
        if len(pair) != 2 or not all("A" <= ch <= "Z" for ch in pair):
            raise ValueError(f"Invalid plugboard pair: {raw!r}. Use two letters like 'AB'.")
        a, b = pair[0], pair[1]
        if a == b:
            raise ValueError(f"Plugboard pair cannot map a letter to itself: {raw!r}.")
        if a in used or b in used:
            raise ValueError(f"Plugboard letter reused in pair {raw!r}.")
        used.add(a)
        used.add(b)
        ia, ib = _char_to_idx(a), _char_to_idx(b)
        mapping[ia] = ib
        mapping[ib] = ia
        normalized.append(f"{min(a, b)}{max(a, b)}")
    return mapping, sorted(normalized)


def _validate_hardware(rotors: list[str], reflector: str) -> tuple[list[str], str]:
    if not isinstance(rotors, list) or len(rotors) != 3:
        raise ValueError("rotors must be a list of exactly 3 rotor names (left, middle, right).")
    norm_rotors = [r.strip().upper() for r in rotors]
    for name in norm_rotors:
        if name not in ROTORS:
            raise ValueError(f"Unknown rotor {name!r}. Valid: {sorted(ROTORS)}.")
    if len(set(norm_rotors)) != 3:
        raise ValueError("All 3 rotors must be distinct in a standard M3 setup.")
    norm_ref = reflector.strip().upper()
    if norm_ref not in REFLECTORS:
        raise ValueError(f"Unknown reflector {norm_ref!r}. Valid: {sorted(REFLECTORS)}.")
    return norm_rotors, norm_ref


def _rotor_forward(c: int, fwd: list[int], pos: int, ring: int) -> int:
    shift = (pos - ring) % 26
    return (fwd[(c + shift) % 26] - shift) % 26


def _rotor_backward(c: int, inv: list[int], pos: int, ring: int) -> int:
    shift = (pos - ring) % 26
    return (inv[(c + shift) % 26] - shift) % 26


def _index_of_coincidence(letters: str) -> float:
    n = len(letters)
    if n < 2:
        return 0.0
    counts = [0] * 26
    for ch in letters:
        counts[_char_to_idx(ch)] += 1
    numerator = sum(c * (c - 1) for c in counts)
    return round(numerator / (n * (n - 1)), 6)


def list_hardware() -> dict[str, Any]:
    """List historical Enigma M3 rotors and reflectors with structural integrity checks."""
    rotor_info = []
    for name, spec in ROTORS.items():
        wiring = spec["wiring"]
        is_bijection = len(set(wiring)) == 26 and set(wiring) == set(ALPHABET)
        rotor_info.append({
            "name": name,
            "wiring": wiring,
            "notch": spec["notch"],
            "year": spec["year"],
            "bijective": is_bijection,
        })
    ref_info = []
    for name, spec in REFLECTORS.items():
        wiring = spec["wiring"]
        fwd = _build_forward(wiring)
        involution = all(fwd[fwd[i]] == i for i in range(26))
        no_fixed_points = all(fwd[i] != i for i in range(26))
        ref_info.append({
            "name": name,
            "wiring": wiring,
            "year": spec["year"],
            "involution": involution,
            "no_fixed_points": no_fixed_points,
        })
    # Standard M3 keyspace approximation (5P3 * 26^3 * 26^2 * 10-pair plugboard)
    return {
        "purpose": "educational-historical-simulation",
        "rotors": rotor_info,
        "reflectors": ref_info,
        "m3_rotor_order_count": 60,
        "window_positions_count": 26 ** 3,
    }


def _simulate(
    text: str,
    rotors: list[str],
    reflector: str,
    rings: str | list[Any],
    positions: str | list[Any],
    plugboard: list[str] | None,
    preserve_non_alpha: bool,
    trace_steps: bool,
) -> dict[str, Any]:
    norm_rotors, norm_ref = _validate_hardware(rotors, reflector)
    ring_vals = _parse_triplet(rings, "rings")
    pos_vals = _parse_triplet(positions, "positions")
    pb_map, pb_pairs = _build_plugboard(plugboard)

    fwds = [_build_forward(ROTORS[r]["wiring"]) for r in norm_rotors]
    invs = [_build_inverse(ROTORS[r]["wiring"]) for r in norm_rotors]
    notches = [_char_to_idx(ROTORS[r]["notch"]) for r in norm_rotors]
    ref_fwd = _build_forward(REFLECTORS[norm_ref]["wiring"])

    out_chars: list[str] = []
    trace: list[dict[str, Any]] = []
    double_steps: list[dict[str, Any]] = []
    alpha_count = 0

    for ch in text:
        upper = ch.upper()
        if not ("A" <= upper <= "Z"):
            if preserve_non_alpha:
                out_chars.append(ch)
            continue
        pos_before = "".join(_idx_to_char(p) for p in pos_vals)
        mid_at_notch = pos_vals[1] == notches[1]
        right_at_notch = pos_vals[2] == notches[2]

        # Authentic Enigma double-stepping anomaly
        is_double_step = False
        if mid_at_notch:
            pos_vals[0] = (pos_vals[0] + 1) % 26
            pos_vals[1] = (pos_vals[1] + 1) % 26
            is_double_step = True
        elif right_at_notch:
            pos_vals[1] = (pos_vals[1] + 1) % 26
        pos_vals[2] = (pos_vals[2] + 1) % 26
        pos_after = "".join(_idx_to_char(p) for p in pos_vals)

        if is_double_step:
            double_steps.append({
                "letter_index": alpha_count,
                "before": pos_before,
                "after": pos_after,
            })

        c0 = _char_to_idx(upper)
        p1 = pb_map[c0]
        r_f = _rotor_forward(p1, fwds[2], pos_vals[2], ring_vals[2])
        m_f = _rotor_forward(r_f, fwds[1], pos_vals[1], ring_vals[1])
        l_f = _rotor_forward(m_f, fwds[0], pos_vals[0], ring_vals[0])
        u = ref_fwd[l_f]
        l_b = _rotor_backward(u, invs[0], pos_vals[0], ring_vals[0])
        m_b = _rotor_backward(l_b, invs[1], pos_vals[1], ring_vals[1])
        r_b = _rotor_backward(m_b, invs[2], pos_vals[2], ring_vals[2])
        c_out = pb_map[r_b]
        out_ch = _idx_to_char(c_out)
        out_chars.append(out_ch)

        if trace_steps:
            trace.append({
                "index": alpha_count,
                "input": upper,
                "positions": pos_after,
                "double_step": is_double_step,
                "path": [
                    upper,
                    _idx_to_char(p1),
                    _idx_to_char(r_f),
                    _idx_to_char(m_f),
                    _idx_to_char(l_f),
                    _idx_to_char(u),
                    _idx_to_char(l_b),
                    _idx_to_char(m_b),
                    _idx_to_char(r_b),
                    out_ch,
                ],
                "output": out_ch,
            })
        alpha_count += 1

    return {
        "output": "".join(out_chars),
        "rotors": norm_rotors,
        "reflector": norm_ref,
        "rings": "".join(_idx_to_char(v) for v in ring_vals),
        "initial_positions": (
            positions.strip().upper()
            if isinstance(positions, str)
            else "".join(_idx_to_char(v) for v in _parse_triplet(positions, "positions"))
        ),
        "final_positions": "".join(_idx_to_char(v) for v in pos_vals),
        "plugboard": pb_pairs,
        "alpha_count": alpha_count,
        "double_step_count": len(double_steps),
        "double_steps": double_steps,
        "trace": trace if trace_steps else [],
    }


def _group_text(text: str, group_size: int) -> str:
    if group_size <= 0:
        return text
    letters = "".join(ch for ch in text if "A" <= ch.upper() <= "Z")
    return " ".join(letters[i : i + group_size] for i in range(0, len(letters), group_size))


def run_enigma(
    text: str,
    rotors: list[str] | None = None,
    reflector: str = "UKW-B",
    rings: str | list[Any] = "AAA",
    positions: str | list[Any] = "AAA",
    plugboard: list[str] | None = None,
    preserve_non_alpha: bool = True,
    trace_steps: bool = False,
    group_size: int = 0,
) -> dict[str, Any]:
    """Run input text through the educational 3-rotor Enigma M3 simulator."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    if not isinstance(group_size, int) or isinstance(group_size, bool) or not (0 <= group_size <= 10):
        raise ValueError("group_size must be an integer between 0 and 10.")
    res = _simulate(
        text=text,
        rotors=rotors or ["I", "II", "III"],
        reflector=reflector,
        rings=rings,
        positions=positions,
        plugboard=plugboard,
        preserve_non_alpha=preserve_non_alpha,
        trace_steps=trace_steps,
    )
    if group_size > 0:
        res["grouped_output"] = _group_text(res["output"], group_size)
    return res


def verify_reciprocity(
    text: str,
    rotors: list[str] | None = None,
    reflector: str = "UKW-B",
    rings: str | list[Any] = "AAA",
    positions: str | list[Any] = "AAA",
    plugboard: list[str] | None = None,
) -> dict[str, Any]:
    """Prove E(E(m)) == m and no letter encrypts to itself for a given Enigma setting."""
    clean = "".join(ch.upper() for ch in text if "A" <= ch.upper() <= "Z")
    enc = run_enigma(
        text=clean,
        rotors=rotors,
        reflector=reflector,
        rings=rings,
        positions=positions,
        plugboard=plugboard,
        preserve_non_alpha=False,
    )
    dec = run_enigma(
        text=enc["output"],
        rotors=rotors,
        reflector=reflector,
        rings=rings,
        positions=positions,
        plugboard=plugboard,
        preserve_non_alpha=False,
    )
    self_matches = [
        {"index": i, "letter": a}
        for i, (a, b) in enumerate(zip(clean, enc["output"]))
        if a == b
    ]
    return {
        "plaintext": clean,
        "ciphertext": enc["output"],
        "roundtrip": dec["output"],
        "reciprocal": dec["output"] == clean,
        "no_self_encryption": len(self_matches) == 0,
        "self_matches": self_matches,
        "double_step_count": enc["double_step_count"],
        "double_steps": enc["double_steps"],
        "plaintext_ioc": _index_of_coincidence(clean),
        "ciphertext_ioc": _index_of_coincidence(enc["output"]),
    }


def _hamming_ratio(a: str, b: str) -> tuple[int, float]:
    n = min(len(a), len(b))
    if n == 0:
        return 0, 0.0
    diff = sum(1 for x, y in zip(a[:n], b[:n]) if x != y)
    return diff, round(diff / n, 4)


def compare_settings(
    text: str,
    rotors: list[str] | None = None,
    reflector: str = "UKW-B",
    rings: str | list[Any] = "AAA",
    positions: str | list[Any] = "AAA",
    plugboard: list[str] | None = None,
) -> dict[str, Any]:
    """Measure ciphertext divergence under small single-parameter key perturbations."""
    clean = "".join(ch.upper() for ch in text if "A" <= ch.upper() <= "Z")
    if not clean:
        raise ValueError("text must contain at least one ASCII letter A-Z.")
    base_rotors, base_ref = _validate_hardware(rotors or ["I", "II", "III"], reflector)
    base_pos = _parse_triplet(positions, "positions")
    base_ring = _parse_triplet(rings, "rings")
    _, base_pb = _build_plugboard(plugboard)

    base = _simulate(clean, base_rotors, base_ref, base_ring, base_pos, base_pb, False, False)
    base_ct = base["output"]

    shifted_pos = [base_pos[0], base_pos[1], (base_pos[2] + 1) % 26]
    shifted_ring = [base_ring[0], base_ring[1], (base_ring[2] + 1) % 26]
    swapped_rotors = [base_rotors[1], base_rotors[0], base_rotors[2]]

    used_pb = {ch for pair in base_pb for ch in pair}
    free_letters = [ch for ch in ALPHABET if ch not in used_pb]
    extra_pb = base_pb + ([free_letters[0] + free_letters[1]] if len(free_letters) >= 2 else [])

    experiments = [
        ("right_position_plus_1", base_rotors, base_ref, base_ring, shifted_pos, base_pb),
        ("right_ring_plus_1", base_rotors, base_ref, shifted_ring, base_pos, base_pb),
        ("swap_left_middle_rotors", swapped_rotors, base_ref, base_ring, base_pos, base_pb),
        ("add_one_plugboard_pair", base_rotors, base_ref, base_ring, base_pos, extra_pb),
    ]
    comparisons = []
    for label, rts, rf, rg, ps, pb in experiments:
        out = _simulate(clean, rts, rf, rg, ps, pb, False, False)["output"]
        diff, ratio = _hamming_ratio(base_ct, out)
        comparisons.append({
            "perturbation": label,
            "ciphertext": out,
            "hamming_distance": diff,
            "divergence_ratio": ratio,
            "ioc": _index_of_coincidence(out),
        })
    return {
        "length": len(clean),
        "baseline_ciphertext": base_ct,
        "baseline_ioc": _index_of_coincidence(base_ct),
        "plaintext_ioc": _index_of_coincidence(clean),
        "comparisons": comparisons,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "list_hardware":
        return list_hardware()
    if name == "run_enigma":
        return run_enigma(**args)
    if name == "verify_reciprocity":
        return verify_reciprocity(**args)
    if name == "compare_settings":
        return compare_settings(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Historical Rotor-Machine Educational Lab CLI")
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
