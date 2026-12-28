"""Pure-Python TSP/VRP optimizer: NN, 2-opt, SA, OX genetic algorithm, Clarke-Wright."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-genetic-tsp-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_tsp",
        "description": "Solve TSP using nearest_neighbor, two_opt, simulated_annealing, or genetic.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "distance_matrix": {"type": "array"},
                "method": {
                    "type": "string",
                    "enum": ["nearest_neighbor", "two_opt", "simulated_annealing", "genetic"],
                    "default": "two_opt",
                },
                "seed": {"type": "integer", "default": 42},
                "generations": {"type": "integer", "default": 120},
                "population_size": {"type": "integer", "default": 40},
                "sa_steps": {"type": "integer", "default": 1500},
                "start_index": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "compare_solvers",
        "description": "Compare NN, 2-opt, SA, and GA TSP solutions on the same instance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "distance_matrix": {"type": "array"},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "evaluate_tour",
        "description": "Validate a TSP tour permutation and report leg distances and total length.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "distance_matrix": {"type": "array"},
                "tour": {"type": "array"},
            },
            "required": ["tour"],
        },
    },
    {
        "name": "solve_vrp_savings",
        "description": "Solve capacitated VRP from a depot using Clarke-Wright savings heuristic.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "distance_matrix": {"type": "array"},
                "demands": {"type": "array"},
                "vehicle_capacity": {"type": "number"},
                "depot": {"type": "integer", "default": 0},
            },
            "required": ["demands", "vehicle_capacity"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _build_dist_matrix(args: dict[str, Any]) -> list[list[float]]:
    if args.get("distance_matrix") is not None:
        raw = args["distance_matrix"]
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValueError("distance_matrix must be at least 2x2")
        n = len(raw)
        mat: list[list[float]] = []
        for i, row in enumerate(raw):
            if not isinstance(row, list) or len(row) != n:
                raise ValueError(f"distance_matrix[{i}] must have length {n}")
            parsed = [float(x) for x in row]
            if any(not math.isfinite(v) or v < 0 for v in parsed):
                raise ValueError("distances must be finite and >= 0")
            mat.append(parsed)
        return mat

    raw_pts = args.get("points")
    if not isinstance(raw_pts, list) or len(raw_pts) < 2:
        raise ValueError("provide 'points' (at least 2 [x, y]) or 'distance_matrix'")
    pts: list[tuple[float, float]] = []
    for i, item in enumerate(raw_pts):
        if isinstance(item, dict) and "x" in item and "y" in item:
            pts.append((float(item["x"]), float(item["y"])))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            pts.append((float(item[0]), float(item[1])))
        else:
            raise ValueError(f"points[{i}] must be [x, y]")
    n = len(pts)
    return [[math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) for j in range(n)] for i in range(n)]


def _tour_length(tour: Sequence[int], dist: list[list[float]]) -> float:
    n = len(tour)
    return sum(dist[tour[i]][tour[(i + 1) % n]] for i in range(n))


def _rotate_to_start(tour: list[int], start: int = 0) -> list[int]:
    if start in tour:
        idx = tour.index(start)
        return tour[idx:] + tour[:idx]
    return tour


def _nearest_neighbor(dist: list[list[float]], start: int = 0) -> list[int]:
    n = len(dist)
    unvisited = set(range(n))
    unvisited.remove(start)
    tour = [start]
    cur = start
    while unvisited:
        nxt = min(unvisited, key=lambda j: (dist[cur][j], j))
        tour.append(nxt)
        unvisited.remove(nxt)
        cur = nxt
    return tour


def _two_opt(tour: list[int], dist: list[list[float]], max_passes: int = 200) -> list[int]:
    n = len(tour)
    if n < 4:
        return list(tour)
    best = list(tour)
    improved = True
    passes = 0
    while improved and passes < max_passes:
        improved = False
        passes += 1
        for i in range(n - 1):
            a, b = best[i], best[(i + 1) % n]
            for j in range(i + 2, n):
                if i == 0 and j == n - 1:
                    continue
                c, d = best[j], best[(j + 1) % n]
                delta = (dist[a][c] + dist[b][d]) - (dist[a][b] + dist[c][d])
                if delta < -1e-10:
                    best[i + 1 : j + 1] = reversed(best[i + 1 : j + 1])
                    improved = True
    return best


def _simulated_annealing(dist: list[list[float]], rng: random.Random, steps: int = 1500) -> list[int]:
    n = len(dist)
    cur = _nearest_neighbor(dist, 0)
    if n < 4:
        return cur
    cur_len = _tour_length(cur, dist)
    best = cur[:]
    best_len = cur_len
    t_start = max(1.0, cur_len / n)
    t_end = 1e-3

    for step in range(steps):
        frac = step / max(1, steps - 1)
        temp = t_start * ((t_end / t_start) ** frac)
        i, j = sorted(rng.sample(range(n), 2))
        if i == 0 and j == n - 1:
            continue
        a, b = cur[i], cur[(i + 1) % n]
        c, d = cur[j], cur[(j + 1) % n]
        delta = (dist[a][c] + dist[b][d]) - (dist[a][b] + dist[c][d])
        if delta < 0 or rng.random() < math.exp(-delta / max(temp, 1e-9)):
            cur[i + 1 : j + 1] = reversed(cur[i + 1 : j + 1])
            cur_len += delta
            if cur_len < best_len - 1e-10:
                best_len = cur_len
                best = cur[:]
    return _two_opt(best, dist, max_passes=50)


def _ox_crossover(p1: list[int], p2: list[int], rng: random.Random) -> list[int]:
    n = len(p1)
    a, b = sorted(rng.sample(range(n), 2))
    child = [-1] * n
    child[a : b + 1] = p1[a : b + 1]
    used = set(child[a : b + 1])
    fill = [x for x in p2[b + 1 :] + p2[: b + 1] if x not in used]
    pos = (b + 1) % n
    for x in fill:
        child[pos] = x
        pos = (pos + 1) % n
    return child


def _genetic_tsp(
    dist: list[list[float]], rng: random.Random, pop_size: int = 40, generations: int = 120
) -> tuple[list[int], list[float]]:
    n = len(dist)
    if n < 4:
        t = _nearest_neighbor(dist, 0)
        return t, [round(_tour_length(t, dist), 6)]
    base = list(range(n))
    population: list[list[int]] = [_nearest_neighbor(dist, 0)]
    while len(population) < pop_size:
        cand = base[:]
        rng.shuffle(cand)
        population.append(cand)

    history: list[float] = []
    elite_k = max(2, pop_size // 10)
    for _ in range(generations):
        scored = sorted(((_tour_length(ind, dist), ind) for ind in population), key=lambda x: x[0])
        history.append(round(scored[0][0], 6))
        next_pop = [scored[i][1][:] for i in range(elite_k)]
        while len(next_pop) < pop_size:
            t1 = min(rng.sample(scored, min(3, len(scored))), key=lambda x: x[0])[1]
            t2 = min(rng.sample(scored, min(3, len(scored))), key=lambda x: x[0])[1]
            child = _ox_crossover(t1, t2, rng)
            if rng.random() < 0.25:
                i, j = rng.sample(range(n), 2)
                child[i], child[j] = child[j], child[i]
            next_pop.append(child)
        population = next_pop

    best_ind = min(population, key=lambda ind: _tour_length(ind, dist))
    polished = _two_opt(best_ind, dist, max_passes=50)
    history.append(round(_tour_length(polished, dist), 6))
    return polished, history


def _tool_solve_tsp(args: dict[str, Any]) -> dict[str, Any]:
    dist = _build_dist_matrix(args)
    n = len(dist)
    method = str(args.get("method", "two_opt"))
    seed = int(args.get("seed", 42))
    start_idx = int(args.get("start_index", 0))
    if not (0 <= start_idx < n):
        raise ValueError("start_index out of range")
    rng = random.Random(seed)

    history: list[float] = []
    if method == "nearest_neighbor":
        tour = _nearest_neighbor(dist, start_idx)
    elif method == "two_opt":
        tour = _two_opt(_nearest_neighbor(dist, start_idx), dist)
    elif method == "simulated_annealing":
        steps = int(args.get("sa_steps", 1500))
        tour = _simulated_annealing(dist, rng, steps=steps)
    elif method == "genetic":
        gens = int(args.get("generations", 120))
        pop = int(args.get("population_size", 40))
        tour, history = _genetic_tsp(dist, rng, pop_size=max(6, pop), generations=max(1, gens))
    else:
        raise ValueError("method must be nearest_neighbor, two_opt, simulated_annealing, or genetic")

    tour = _rotate_to_start(tour, start_idx)
    out: dict[str, Any] = {
        "method": method,
        "city_count": n,
        "tour": tour,
        "closed_tour": tour + [tour[0]],
        "length": round(_tour_length(tour, dist), 6),
    }
    if history:
        out["initial_best"] = history[0]
        out["final_best"] = history[-1]
        out["generations_recorded"] = len(history)
    return out


def _tool_compare(args: dict[str, Any]) -> dict[str, Any]:
    dist = _build_dist_matrix(args)
    seed = int(args.get("seed", 42))
    nn = _nearest_neighbor(dist, 0)
    nn_len = _tour_length(nn, dist)
    two = _two_opt(nn, dist)
    sa = _simulated_annealing(dist, random.Random(seed), steps=1000)
    ga, _ = _genetic_tsp(dist, random.Random(seed), pop_size=32, generations=80)
    results = {}
    for name, tour in (("nearest_neighbor", nn), ("two_opt", two), ("simulated_annealing", sa), ("genetic", ga)):
        length = _tour_length(tour, dist)
        results[name] = {
            "length": round(length, 6),
            "tour": _rotate_to_start(tour, 0),
            "improvement_vs_nn": round(nn_len - length, 6),
        }
    best_name = min(results, key=lambda k: results[k]["length"])
    return {"city_count": len(dist), "best_method": best_name, "best_length": results[best_name]["length"], "comparison": results}


def _tool_evaluate(args: dict[str, Any]) -> dict[str, Any]:
    dist = _build_dist_matrix(args)
    n = len(dist)
    raw_tour = args.get("tour")
    if not isinstance(raw_tour, list):
        raise ValueError("tour must be a list of city indices")
    tour = [int(i) for i in raw_tour]
    valid = len(tour) == n and set(tour) == set(range(n))
    if not valid:
        return {"valid": False, "city_count": n, "tour_length_nodes": len(tour), "length": None}
    legs = [round(dist[tour[i]][tour[(i + 1) % n]], 6) for i in range(n)]
    return {"valid": True, "city_count": n, "tour": tour, "legs": legs, "length": round(sum(legs), 6)}


def _tool_vrp_savings(args: dict[str, Any]) -> dict[str, Any]:
    dist = _build_dist_matrix(args)
    n = len(dist)
    depot = int(args.get("depot", 0))
    cap = float(args.get("vehicle_capacity", 0.0))
    raw_dem = args.get("demands")
    if not isinstance(raw_dem, list) or len(raw_dem) != n:
        raise ValueError(f"demands must have length {n}")
    demands = [float(d) for d in raw_dem]
    if cap <= 0 or not (0 <= depot < n):
        raise ValueError("vehicle_capacity must be > 0 and depot in range")
    customers = [i for i in range(n) if i != depot]
    if any(demands[c] > cap for c in customers):
        raise ValueError("a customer demand exceeds vehicle_capacity")

    # Initial singleton routes: one vehicle per customer
    routes: dict[int, list[int]] = {c: [c] for c in customers}
    route_load: dict[int, float] = {c: demands[c] for c in customers}
    owner: dict[int, int] = {c: c for c in customers}

    savings: list[tuple[float, int, int]] = []
    for i_pos in range(len(customers)):
        i = customers[i_pos]
        for j_pos in range(i_pos + 1, len(customers)):
            j = customers[j_pos]
            sav = dist[depot][i] + dist[depot][j] - dist[i][j]
            savings.append((sav, i, j))
    savings.sort(key=lambda x: -x[0])

    for sav, i, j in savings:
        if sav <= 0:
            break
        ri = owner[i]
        rj = owner[j]
        if ri == rj:
            continue
        if route_load[ri] + route_load[rj] > cap + 1e-9:
            continue
        route_i = routes[ri]
        route_j = routes[rj]
        merged: list[int] | None = None
        if route_i[-1] == i and route_j[0] == j:
            merged = route_i + route_j
        elif route_i[-1] == i and route_j[-1] == j:
            merged = route_i + list(reversed(route_j))
        elif route_i[0] == i and route_j[0] == j:
            merged = list(reversed(route_i)) + route_j
        elif route_i[0] == i and route_j[-1] == j:
            merged = route_j + route_i
        if merged is not None:
            routes[ri] = merged
            route_load[ri] += route_load[rj]
            for c in route_j:
                owner[c] = ri
            del routes[rj]
            del route_load[rj]

    out_routes: list[dict[str, Any]] = []
    total_dist = 0.0
    for rid, custs in sorted(routes.items()):
        full = [depot] + custs + [depot]
        r_dist = sum(dist[full[k]][full[k + 1]] for k in range(len(full) - 1))
        total_dist += r_dist
        out_routes.append(
            {
                "route": full,
                "load": round(route_load[rid], 6),
                "utilization": round(route_load[rid] / cap, 6),
                "distance": round(r_dist, 6),
            }
        )
    return {
        "depot": depot,
        "vehicle_capacity": cap,
        "vehicle_count": len(out_routes),
        "total_distance": round(total_dist, 6),
        "routes": out_routes,
    }


_DISPATCH = {
    "solve_tsp": _tool_solve_tsp,
    "compare_solvers": _tool_compare,
    "evaluate_tour": _tool_evaluate,
    "solve_vrp_savings": _tool_vrp_savings,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="genetic_tsp_opt")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
