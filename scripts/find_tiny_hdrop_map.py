"""
Find a tiny map where open-as-wall causes an h-drop when g improves.

Searches by shrinking the known reopen_demo crop and trying compact random
mazes. On a hit, writes:
  maps/custom/custom_map/reopen_demo_tiny.map
  tests/scenario_lists/reopen_demo_tiny.csv
  maps/custom/custom_scan/reopen_demo_tiny.map.scen
  maps/custom/custom_map/reopen_demo_tiny_story.txt

Usage (from repo root):
    pypy scripts/find_tiny_hdrop_map.py
"""

from __future__ import annotations

import os
import random
import sys
import time
from collections import deque
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from algorithms.AStar import AStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid

Grid = List[List[int]]
Pos = Tuple[int, int]


class TracingLE(MxbaeStarLE):
    """Records every live oracle call (skips cache/manhattan) for story mining."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.oracle_trace: List[dict] = []

    def calc_h(self, v1: Node, v2: Node) -> float:
        self.latest_oracle_query = None
        h = super().calc_h(v1, v2)
        q = self.latest_oracle_query
        if q is None or q[0] != v1.position:
            return h
        self.oracle_trace.append(
            {
                "pos": v1.position,
                "g": v1.g,
                "h": h if h >= 0 else -h,
                "open_blocked": set(self.latest_oracle_open_blocked),
                "path": list(self.latest_oracle_path),
            }
        )
        return h


def connected(grid: Grid, start: Pos, goal: Pos) -> bool:
    h, w = len(grid), len(grid[0])
    if grid[start[0]][start[1]] or grid[goal[0]][goal[1]]:
        return False
    q = deque([start])
    seen = {start}
    while q:
        r, c = q.popleft()
        if (r, c) == goal:
            return True
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and grid[nr][nc] == 0 and (nr, nc) not in seen:
                seen.add((nr, nc))
                q.append((nr, nc))
    return False


def free_count(grid: Grid) -> int:
    return sum(1 for row in grid for v in row if v == 0)


def astar_cost(grid: Grid, start: Pos, goal: Pos) -> Optional[int]:
    dims = (len(grid[0]), len(grid))
    algo = AStar(grid, start, goal, dims)
    algo.visualize = False
    try:
        gen = algo.search(Node(start), Node(goal))
        while True:
            next(gen)
    except StopIteration as e:
        cost = e.value.get("cost") if e.value else None
        return cost if isinstance(cost, int) and cost >= 0 else None


def find_hdrop_story(trace: List[dict]) -> Optional[dict]:
    by_pos: Dict[Pos, List[dict]] = {}
    for e in trace:
        if e["h"] is None or e["h"] == float("inf"):
            continue
        by_pos.setdefault(e["pos"], []).append(e)

    best = None
    for pos, events in by_pos.items():
        for i, a in enumerate(events):
            for b in events[i + 1 :]:
                if a["g"] is None or b["g"] is None:
                    continue
                if not (a["g"] > b["g"] and a["h"] > b["h"]):
                    continue
                unlocked = a["open_blocked"] - b["open_blocked"]
                through = [u for u in unlocked if u in b["path"]]
                if not through and not unlocked:
                    continue
                key_u = through[0] if through else (next(iter(unlocked)) if unlocked else None)
                if key_u is None:
                    continue
                story = {
                    "v": pos,
                    "u": key_u,
                    "g1": a["g"],
                    "h1": a["h"],
                    "g2": b["g"],
                    "h2": b["h"],
                    "blocked1": sorted(a["open_blocked"]),
                    "blocked2": sorted(b["open_blocked"]),
                    "path_through_u": key_u in b["path"],
                }
                # Prefer stories where the later path actually uses u.
                score = (0 if story["path_through_u"] else 1, a["h"] - b["h"], -len(unlocked))
                if best is None or score < best[0]:
                    best = (score, story)
    return best[1] if best else None


def run_trace(grid: Grid, start: Pos, goal: Pos, timeout: float = 8.0) -> Tuple[Optional[dict], Optional[str]]:
    dims = (len(grid[0]), len(grid))
    algo = TracingLE(grid, start, goal, dims)
    algo.visualize = False
    t0 = time.time()
    status = "OK"
    try:
        gen = algo.search(Node(start), Node(goal))
        while True:
            if time.time() - t0 > timeout:
                status = "TIMEOUT"
                break
            next(gen)
    except StopIteration:
        status = "OK"
    except Exception as e:  # noqa: BLE001
        status = f"EXC:{e}"
    story = find_hdrop_story(algo.oracle_trace)
    return story, status


def crop_from_src(src: Grid, r0: int, r1: int, c0: int, c1: int) -> Grid:
    h = r1 - r0 + 1
    w = c1 - c0 + 1
    grid = [[1] * w for _ in range(h)]
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            grid[r - r0][c - c0] = 1 if src[r][c] else 0
    for c in range(w):
        grid[0][c] = grid[h - 1][c] = 1
    for r in range(h):
        grid[r][0] = grid[r][w - 1] = 1
    return grid


def write_map(path: str, grid: Grid) -> None:
    h, w = len(grid), len(grid[0])
    lines = ["type octile", f"height {h}", f"width {w}", "map"]
    for row in grid:
        lines.append("".join("@" if v else "." for v in row))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_story_files(
    grid: Grid,
    start: Pos,
    goal: Pos,
    story: dict,
    optimal: int,
) -> None:
    map_rel = "maps/custom/custom_map/reopen_demo_tiny.map"
    map_path = os.path.join(REPO_ROOT, map_rel)
    write_map(map_path, grid)

    csv_path = os.path.join(REPO_ROOT, "tests/scenario_lists/reopen_demo_tiny.csv")
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("map_file,start,goal\n")
        f.write(f"{map_rel},{start[0]}_{start[1]},{goal[0]}_{goal[1]}\n")

    scen_dir = os.path.join(REPO_ROOT, "maps/custom/custom_scan")
    os.makedirs(scen_dir, exist_ok=True)
    scen_path = os.path.join(scen_dir, "reopen_demo_tiny.map.scen")
    # Moving AI: bucket map w h start_col start_row goal_col goal_row opt
    with open(scen_path, "w", encoding="utf-8") as f:
        f.write("version 1\n")
        f.write(
            f"0\treopen_demo_tiny.map\t{len(grid[0])}\t{len(grid)}\t"
            f"{start[1]}\t{start[0]}\t{goal[1]}\t{goal[0]}\t{float(optimal):.8f}\n"
        )

    story_path = os.path.join(REPO_ROOT, "maps/custom/custom_map/reopen_demo_tiny_story.txt")
    with open(story_path, "w", encoding="utf-8") as f:
        f.write(f"map={map_rel}\n")
        f.write(f"size={len(grid[0])}x{len(grid)} free={free_count(grid)}\n")
        f.write(f"start={start[0]}_{start[1]}\n")
        f.write(f"goal={goal[0]}_{goal[1]}\n")
        f.write(f"optimal={optimal}\n")
        f.write(f"v={story['v'][0]}_{story['v'][1]}\n")
        f.write(f"u={story['u'][0]}_{story['u'][1]}\n")
        f.write(f"g1={story['g1']} h1={story['h1']}\n")
        f.write(f"g2={story['g2']} h2={story['h2']}\n")
        f.write(f"path_through_u={story['path_through_u']}\n")
        f.write(f"blocked1={story['blocked1']}\n")
        f.write(f"blocked2={story['blocked2']}\n")


def try_candidate(grid: Grid, start: Pos, goal: Pos, best: Optional[dict]) -> Optional[dict]:
    if not connected(grid, start, goal):
        return best
    opt = astar_cost(grid, start, goal)
    if opt is None:
        return best
    story, status = run_trace(grid, start, goal)
    if story is None:
        return best
    area = len(grid) * len(grid[0])
    free = free_count(grid)
    cand = {
        "grid": grid,
        "start": start,
        "goal": goal,
        "story": story,
        "optimal": opt,
        "area": area,
        "free": free,
        "status": status,
    }
    if best is None or (free, area) < (best["free"], best["area"]):
        print(
            f"HIT free={free} area={area} size={len(grid[0])}x{len(grid)} "
            f"v={story['v']} u={story['u']} g {story['g1']}->{story['g2']} "
            f"h {story['h1']}->{story['h2']} status={status}",
            flush=True,
        )
        return cand
    return best


def random_maze(h: int, w: int, wall_prob: float, rng: random.Random) -> Grid:
    grid = [[1 if rng.random() < wall_prob else 0 for _ in range(w)] for _ in range(h)]
    for c in range(w):
        grid[0][c] = grid[h - 1][c] = 1
    for r in range(h):
        grid[r][0] = grid[r][w - 1] = 1
    return grid


def main() -> None:
    best: Optional[dict] = None

    # 1) Shrink known reopen seed crop from maze512-2-9.
    src = load_map_to_grid(os.path.join(REPO_ROOT, "maps/maze/maze_map/maze512-2-9.map"))
    S, G = (148, 145), (158, 145)
    r0, r1, c0, c1 = 133, 159, 133, 157
    print("=== shrinking known reopen crop ===", flush=True)
    # Start from known good box; greedy shrink while story survives.
    base = crop_from_src(src, r0, r1, c0, c1)
    ns = (S[0] - r0, S[1] - c0)
    ng = (G[0] - r0, G[1] - c0)
    best = try_candidate(base, ns, ng, best)

    changed = True
    while changed and best is not None:
        changed = False
        gr = best["grid"]
        h, w = len(gr), len(gr[0])
        # Map local start/goal back is already local in best.
        for name, nr0, nr1, nc0, nc1 in (
            ("trim_top", 1, h - 1, 0, w - 1),
            ("trim_bot", 0, h - 2, 0, w - 1),
            ("trim_left", 0, h - 1, 1, w - 1),
            ("trim_right", 0, h - 1, 0, w - 2),
        ):
            if nr1 - nr0 + 1 < 6 or nc1 - nc0 + 1 < 6:
                continue
            sub = [list(row[nc0 : nc1 + 1]) for row in gr[nr0 : nr1 + 1]]
            # Re-apply border walls.
            hh, ww = len(sub), len(sub[0])
            for c in range(ww):
                sub[0][c] = sub[hh - 1][c] = 1
            for r in range(hh):
                sub[r][0] = sub[r][ww - 1] = 1
            st = best["start"]
            go = best["goal"]
            nst = (st[0] - nr0, st[1] - nc0)
            ngo = (go[0] - nr0, go[1] - nc0)
            if not (0 < nst[0] < hh - 1 and 0 < nst[1] < ww - 1):
                continue
            if not (0 < ngo[0] < hh - 1 and 0 < ngo[1] < ww - 1):
                continue
            prev = (best["free"], best["area"])
            cand = try_candidate(sub, nst, ngo, None)
            if cand is not None and (cand["free"], cand["area"]) < prev:
                best = cand
                changed = True
                print(f"  accepted {name}", flush=True)
                break

    # 2) Random compact maps.
    print("=== random compact search ===", flush=True)
    rng = random.Random(42)
    for size in range(8, 13):
        for wall_prob in (0.25, 0.35, 0.45):
            for _ in range(40):
                grid = random_maze(size, size, wall_prob, rng)
                frees = [(r, c) for r in range(1, size - 1) for c in range(1, size - 1) if grid[r][c] == 0]
                if len(frees) < 6:
                    continue
                start, goal = rng.sample(frees, 2)
                if abs(start[0] - goal[0]) + abs(start[1] - goal[1]) < 4:
                    continue
                best = try_candidate(grid, start, goal, best)

    # 3) Also try existing reopen_demo.map as-is.
    demo = load_map_to_grid(os.path.join(REPO_ROOT, "maps/custom/custom_map/reopen_demo.map"))
    best = try_candidate(demo, (15, 12), (25, 12), best)

    if best is None:
        print("No h-drop story found.", file=sys.stderr)
        sys.exit(1)

    write_story_files(best["grid"], best["start"], best["goal"], best["story"], best["optimal"])
    print("\n=== BEST ===", flush=True)
    print(f"size={len(best['grid'][0])}x{len(best['grid'])} free={best['free']}", flush=True)
    print(f"start={best['start']} goal={best['goal']} optimal={best['optimal']}", flush=True)
    print(f"story={best['story']}", flush=True)
    print("Wrote reopen_demo_tiny.map / csv / scen / story.txt", flush=True)


if __name__ == "__main__":
    main()
