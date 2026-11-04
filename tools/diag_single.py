"""Single-map, single-algorithm diagnostic for reopen and freeze-vs-slow.

Does not write benchmark CSVs. Prints PID at startup so an external sampler
(py-spy) can attach. On a closed-list reopen exception, reports whether the
cell is a known wall (Cause A) or a free cell (Cause B).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import threading
import time
import traceback
from typing import Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from algorithms.SearchAlgorithm import AlgorithmTimeout
from core.algorithm_registry import ALGORITHM_MAP
from core.data_structures.Node import Node
from core.map_loader import load_3d_vxl_to_1d_array, load_map_to_grid


def parse_pos(text: str) -> Tuple[int, ...]:
    parts = [p for p in text.strip().split("_") if p != ""]
    return tuple(int(p) for p in parts)


def wrap_get_low_level(algo) -> None:
    """Stash the live oracle so the heartbeat thread can read nodes_generated."""
    original = algo.get_low_level

    def wrapped():
        oracle = original()
        algo._diag_live_oracle = oracle
        deadline = getattr(algo, "deadline", None)
        if deadline is not None:
            oracle.deadline = deadline
        return oracle

    algo.get_low_level = wrapped  # type: ignore[method-assign]


def heartbeat_loop(algo, interval: float, stop: threading.Event, t0: float) -> None:
    last_oracle_gen = 0
    while not stop.wait(interval):
        elapsed = time.perf_counter() - t0
        oracle = getattr(algo, "_diag_live_oracle", None)
        oracle_gen = getattr(oracle, "nodes_generated", 0) if oracle is not None else 0
        delta = oracle_gen - last_oracle_gen
        last_oracle_gen = oracle_gen
        print(
            f"[heartbeat t={elapsed:7.1f}s] expanded={algo.nodes_expanded} "
            f"sensing={len(getattr(algo, 'sensing', ()))} "
            f"walls={len(getattr(algo, 'wall_list', ()))} "
            f"local_gen={getattr(algo, 'local_generated', 0)} "
            f"oracle_gen={oracle_gen} oracle_delta={delta}",
            flush=True,
        )


def inspect_reopen(algo, exc: BaseException) -> None:
    msg = str(exc)
    print(f"REOPEN EXCEPTION: {msg}", flush=True)
    match = re.search(
        r"(Forward|Backward) would reopen closed node \(([^)]+)\): "
        r"closed g=(-?\d+(?:\.\d+)?), new g=(-?\d+(?:\.\d+)?)",
        msg,
    )
    if not match:
        print("Could not parse reopen position from message.", flush=True)
        return
    direction, pos_str, closed_g, new_g = match.groups()
    pos = tuple(int(float(p.strip())) for p in pos_str.split(","))
    in_wall = pos in getattr(algo, "wall_list", set())
    in_sensing = pos in getattr(algo, "sensing", set())
    closed_map = (
        getattr(algo, "closed_f", {}) if direction == "Forward"
        else getattr(algo, "closed_b", {})
    )
    closed_node = closed_map.get(pos)
    print(f"  direction={direction}", flush=True)
    print(f"  position={pos}", flush=True)
    print(f"  closed_g={closed_g} new_g={new_g}", flush=True)
    print(f"  in wall_list={in_wall}", flush=True)
    print(f"  in sensing={in_sensing}", flush=True)
    if closed_node is not None:
        print(
            f"  closed_node.g={closed_node.g} parent={getattr(closed_node, 'parent', None)}",
            flush=True,
        )
    if in_wall:
        print("  verdict: Cause A (sensed-wall false positive)", flush=True)
    else:
        print("  verdict: Cause B (genuine free-cell reopen)", flush=True)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Single-scenario algorithm diagnostic (repo-root relative paths).",
    )
    parser.add_argument("--map", required=True, help="Map path relative to repo root.")
    parser.add_argument("--start", required=True, help="start as x_y or x_y_z")
    parser.add_argument("--goal", required=True, help="goal as x_y or x_y_z")
    parser.add_argument("--algo", required=True, help="ALGORITHM_MAP key, e.g. TD_MultiEvalOE")
    parser.add_argument("--timeout", type=int, default=300, metavar="SEC")
    parser.add_argument(
        "--heartbeat",
        type=float,
        default=30.0,
        metavar="SEC",
        help="Heartbeat interval; 0 disables the heartbeat thread.",
    )
    args = parser.parse_args(argv)

    algo_cls = ALGORITHM_MAP.get(args.algo)
    if algo_cls is None:
        valid = ", ".join(sorted(ALGORITHM_MAP))
        print(f"Unknown algorithm {args.algo!r}. Valid: {valid}", file=sys.stderr)
        return 2

    map_path = (
        args.map if os.path.isabs(args.map) else os.path.join(PROJECT_ROOT, args.map)
    )
    start_pos = parse_pos(args.start)
    goal_pos = parse_pos(args.goal)
    is_3d = len(start_pos) == 3

    print(f"PID {os.getpid()}", flush=True)
    print(f"Loading map {args.map} ...", flush=True)
    if is_3d:
        grid, dimensions = load_3d_vxl_to_1d_array(map_path)
    else:
        grid = load_map_to_grid(map_path)
        dimensions = (len(grid[0]) if grid else 0, len(grid))
    print(f"Map loaded dimensions={dimensions}", flush=True)

    algo = algo_cls(grid, start_pos, goal_pos, dimensions=dimensions)
    algo.visualize = False
    t0 = time.perf_counter()
    algo.deadline = t0 + args.timeout
    if hasattr(algo, "get_low_level"):
        wrap_get_low_level(algo)

    stop = threading.Event()
    if args.heartbeat > 0:
        threading.Thread(
            target=heartbeat_loop,
            args=(algo, args.heartbeat, stop, t0),
            daemon=True,
        ).start()

    vs, vg = Node(start_pos), Node(goal_pos)
    generator = algo.search(vs, vg)
    final_state = None
    timed_out = False
    try:
        while True:
            if time.perf_counter() - t0 > args.timeout:
                timed_out = True
                print(f"TIMEOUT after {args.timeout}s (outer loop)", flush=True)
                break
            final_state = next(generator)
            if final_state and (
                final_state.get("path") or final_state.get("status") == "INVALID_SCENARIO"
            ):
                break
    except StopIteration as e:
        if e.value:
            final_state = e.value
    except AlgorithmTimeout as e:
        timed_out = True
        print(f"TIMEOUT (oracle deadline): {e}", flush=True)
    except Exception as e:
        stop.set()
        elapsed = time.perf_counter() - t0
        print(f"CRASH after {elapsed:.2f}s: {type(e).__name__}: {e}", flush=True)
        if "reopen" in str(e).lower():
            inspect_reopen(algo, e)
        else:
            traceback.print_exc()
        return 1
    finally:
        stop.set()

    elapsed = time.perf_counter() - t0
    cost = final_state.get("cost", -1) if final_state else -1
    status = "TIMEOUT" if timed_out else "DONE"
    print(
        f"{status} {elapsed:.2f}s cost={cost} expanded={getattr(algo, 'nodes_expanded', 0)} "
        f"sensing={len(getattr(algo, 'sensing', ()))} "
        f"local_gen={getattr(algo, 'local_generated', 0)}",
        flush=True,
    )
    return 0 if not timed_out else 3


if __name__ == "__main__":
    raise SystemExit(main())
