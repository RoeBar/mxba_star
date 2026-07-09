"""
Reopen / optimality checker.

Runs algorithms from the registry over a scenario-list CSV (map_file,start,goal
with row_col positions, same format as core/benchmark_resumable.py), fully
in-memory (no CSV logging). For each scenario it:
  - catches any exception raised by the algorithm (e.g. the closed-node reopen
    assert) and reports it,
  - compares the returned path cost against A* on the same scenario.

Usage (from repo root, CPython or PyPy):
    python scripts/check_reopen.py --list-file tests/scenario_lists/no_reopen_error.csv \
        --algorithms MxbaeStar,MxbaeStarLE,MxbaeStar_MultiEval,MxbaeStar_MultiEvalLE

    pypy scripts/check_reopen.py --list-file tests/scenario_lists/no_reopen_test.csv \
        --algorithms MxbaeStar_MultiEval,MxbaeStar_MultiEvalLE --output out.csv

Exit code is 0 when every run succeeds with an optimal cost, 1 otherwise.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from typing import Dict, List, Optional, Tuple, Type

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from algorithms.AStar import AStar
from core.algorithm_registry import ALGORITHM_REGISTRY
from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array

REGISTRY: Dict[str, Type] = dict(ALGORITHM_REGISTRY)


def parse_scenarios(list_file: str) -> List[dict]:
    """Parse a scenario-list CSV into scenario dicts (2D and 3D supported)."""
    path = list_file if os.path.isabs(list_file) else os.path.join(REPO_ROOT, list_file)
    if not os.path.exists(path):
        raise FileNotFoundError(f"List file not found: {path}")

    scenarios: List[dict] = []
    with open(path, newline="") as f:
        reader = csv.DictReader(row for row in f if not row.strip().startswith("#"))
        for row_num, row in enumerate(reader, start=1):
            map_file = row["map_file"].strip()
            start_parts = row["start"].strip().split("_")
            goal_parts = row["goal"].strip().split("_")
            is_3d = len(start_parts) == 3

            if is_3d:
                start_pos = tuple(int(p) for p in start_parts)  # (col, row, z)
                goal_pos = tuple(int(p) for p in goal_parts)
            else:
                start_pos = (int(start_parts[0]), int(start_parts[1]))  # (row, col)
                goal_pos = (int(goal_parts[0]), int(goal_parts[1]))

            scenarios.append(
                {
                    "id": row_num,
                    "map_file": map_file,
                    "is_3d": is_3d,
                    "start": start_pos,
                    "goal": goal_pos,
                }
            )
    return scenarios


_map_cache: Dict[str, Tuple[object, Tuple]] = {}


def get_map(map_file: str, is_3d: bool) -> Tuple[object, Tuple]:
    if map_file not in _map_cache:
        map_path = map_file if os.path.isabs(map_file) else os.path.join(REPO_ROOT, map_file)
        if is_3d:
            grid, dims = load_3d_vxl_to_1d_array(map_path)
        else:
            grid = load_map_to_grid(map_path)
            dims = (len(grid[0]) if grid else 0, len(grid))
        _map_cache[map_file] = (grid, dims)
    return _map_cache[map_file]


def run_algorithm(
    algo_cls: Type, grid, dims: Tuple, start: Tuple, goal: Tuple
) -> Tuple[Optional[float], Optional[str], float]:
    """Run one algorithm headlessly. Returns (cost, error, elapsed_seconds)."""
    algo = algo_cls(grid, start, goal, dimensions=dims)
    algo.visualize = False
    gen = algo.search(Node(start), Node(goal))
    t0 = time.perf_counter()
    try:
        while True:
            next(gen)
    except StopIteration as e:
        elapsed = time.perf_counter() - t0
        cost = e.value.get("cost") if e.value else None
        return cost, None, elapsed
    except Exception as e:  # noqa: BLE001 - report any algorithm failure
        elapsed = time.perf_counter() - t0
        return None, f"{type(e).__name__}: {e}", elapsed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check algorithms for reopen errors and cost optimality vs A*."
    )
    parser.add_argument("--list-file", required=True, help="Scenario-list CSV path.")
    parser.add_argument(
        "--algorithms",
        required=True,
        help="Comma-separated algorithm names from core/algorithm_registry.py.",
    )
    parser.add_argument("--limit", type=int, default=None, help="Only run first N scenarios.")
    parser.add_argument("--offset", type=int, default=0, help="Skip first N scenarios.")
    parser.add_argument("--output", default=None, help="Optional CSV report output path.")
    args = parser.parse_args()

    algo_names = [name.strip() for name in args.algorithms.split(",") if name.strip()]
    unknown = [name for name in algo_names if name not in REGISTRY]
    if unknown:
        print(f"Unknown algorithms: {unknown}", file=sys.stderr)
        print(f"Available: {sorted(REGISTRY)}", file=sys.stderr)
        sys.exit(2)

    scenarios = parse_scenarios(args.list_file)
    scenarios = scenarios[args.offset:]
    if args.limit is not None:
        scenarios = scenarios[: args.limit]

    print(f"Scenarios: {len(scenarios)} | Algorithms: {', '.join(algo_names)}")

    rows: List[dict] = []
    n_error = 0
    n_suboptimal = 0

    for scen in scenarios:
        grid, dims = get_map(scen["map_file"], scen["is_3d"])
        start, goal = scen["start"], scen["goal"]

        optimal, astar_err, _ = run_algorithm(AStar, grid, dims, start, goal)
        if astar_err is not None:
            print(f"[{scen['id']}] A* FAILED on {scen['map_file']} {start}->{goal}: {astar_err}")
            n_error += 1
            continue

        for name in algo_names:
            cost, error, elapsed = run_algorithm(REGISTRY[name], grid, dims, start, goal)
            if error is not None:
                status = "ERROR"
                n_error += 1
            elif cost != optimal:
                status = "SUBOPTIMAL"
                n_suboptimal += 1
            else:
                status = "OK"

            rows.append(
                {
                    "id": scen["id"],
                    "map": scen["map_file"],
                    "start": "_".join(map(str, start)),
                    "goal": "_".join(map(str, goal)),
                    "algorithm": name,
                    "cost": cost,
                    "optimal": optimal,
                    "status": status,
                    "time": round(elapsed, 3),
                    "error": error or "",
                }
            )
            marker = "" if status == "OK" else f"  <<< {status}"
            print(
                f"[{scen['id']:>4}] {name:<22} cost={cost} optimal={optimal} "
                f"({elapsed:.2f}s){marker}"
            )
            if error:
                print(f"       {error}")

    print(
        f"\nDone: {len(rows)} runs | OK={len(rows) - n_error - n_suboptimal} "
        f"| ERROR={n_error} | SUBOPTIMAL={n_suboptimal}"
    )

    if args.output:
        out_path = args.output if os.path.isabs(args.output) else os.path.join(REPO_ROOT, args.output)
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [])
            writer.writeheader()
            writer.writerows(rows)
        print(f"Report written: {out_path}")

    sys.exit(1 if (n_error or n_suboptimal) else 0)


if __name__ == "__main__":
    main()
