"""
Professor demo: open-as-wall makes h drop when g improves.

Headless contrast on maps/custom/custom_map/reopen_demo_tiny.map:
  1) Old LowLevelMxbaeStar.is_wall (open nodes as walls) -> reopen / h-drop story
  2) Known-obstacles-only is_wall -> OK cost=64

Optional graphic debug GUI (--gui):
  Magenta cells = open-as-wall virtual walls
  Orange ghost  = latest oracle path
  Cyan outline  = oracle query cell
  Auto-pauses when watched cell h drops

Story (see maps/custom/custom_map/reopen_demo_tiny_story.txt):
  v=(14,21)  u=(13,21)
  g: 14 -> 10   h: 36 -> 34   path through u

Usage (from repo root):
    pypy scripts/demo_reopen_map.py              # headless contrast
    python scripts/demo_reopen_map.py --gui      # interactive debug GUI
    python scripts/demo_hdrop_frames.py          # two professor PNGs
    python scripts/demo_reopen_map.py --frames   # same as demo_hdrop_frames.py
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Optional, Tuple, Type

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from algorithms.MXBAE_Star.LowLevelMxbaeStar import LowLevelMxbaeStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid

MAP_FILE = "maps/custom/custom_map/reopen_demo_tiny.map"
START = (15, 12)
GOAL = (25, 12)
WATCH_V = (14, 21)
STORY_U = (13, 21)
EXPECTED_OPTIMAL = 64


def _run(algo_cls: Type, grid, dims: Tuple[int, int]) -> Tuple[Optional[float], Optional[str], float]:
    algo = algo_cls(grid, START, GOAL, dimensions=dims)
    algo.visualize = False
    t0 = time.perf_counter()
    try:
        gen = algo.search(Node(START), Node(GOAL))
        while True:
            next(gen)
    except StopIteration as e:
        elapsed = time.perf_counter() - t0
        cost = e.value.get("cost") if e.value else None
        return cost, None, elapsed
    except Exception as e:  # noqa: BLE001
        elapsed = time.perf_counter() - t0
        return None, f"{type(e).__name__}: {e}", elapsed


def _known_obstacles_only_is_wall(self, vn: Node) -> bool:
    return vn.position in self.known_obstacles


def run_headless() -> int:
    map_path = os.path.join(REPO_ROOT, MAP_FILE)
    grid = load_map_to_grid(map_path)
    dims = (len(grid[0]), len(grid))

    print(f"Map: {MAP_FILE}  size={dims[0]}x{dims[1]}  start={START}  goal={GOAL}")
    print(f"Story: watch v={WATCH_V}  virtual-wall u={STORY_U}")
    print(f"       expected g 14->10, h 36->34 (path through u)")
    print(f"Algorithm: MxbaeStarLE")
    print()

    print("=== 1) OLD is_wall (open node with worse/equal g treated as wall) ===")
    cost, err, dt = _run(MxbaeStarLE, grid, dims)
    if err and "reopen" in err.lower():
        print(f"REOPEN (as expected)  t={dt:.3f}s")
        print(f"  {err}")
    elif err:
        print(f"UNEXPECTED ERROR  t={dt:.3f}s")
        print(f"  {err}")
        return 1
    else:
        print(f"UNEXPECTED OK cost={cost}  t={dt:.3f}s  (expected reopen)")
        return 1

    print()
    print("=== 2) FIXED is_wall (known obstacles only) ===")
    original = LowLevelMxbaeStar.is_wall
    LowLevelMxbaeStar.is_wall = _known_obstacles_only_is_wall
    try:
        cost, err, dt = _run(MxbaeStarLE, grid, dims)
    finally:
        LowLevelMxbaeStar.is_wall = original

    if err:
        print(f"FAILED  t={dt:.3f}s")
        print(f"  {err}")
        return 1
    if cost != EXPECTED_OPTIMAL:
        print(f"OK but wrong cost={cost} (expected {EXPECTED_OPTIMAL})  t={dt:.3f}s")
        return 1
    print(f"OK cost={cost}  t={dt:.3f}s")
    print()
    print("Demo complete: old open-as-wall is_wall causes reopen; obstacles-only does not.")
    print("For the graphic story:  python scripts/demo_reopen_map.py --gui")
    print("  Space=play  Right=step  Magenta=open-as-wall  Orange=oracle path")
    print("For two screenshots:    python scripts/demo_hdrop_frames.py")
    return 0


def run_frames() -> int:
    """Delegate to demo_hdrop_frames.py (needs CPython + pygame)."""
    import importlib.util

    path = os.path.join(REPO_ROOT, "scripts", "demo_hdrop_frames.py")
    spec = importlib.util.spec_from_file_location("demo_hdrop_frames", path)
    if spec is None or spec.loader is None:
        print(f"Cannot load {path}", file=sys.stderr)
        return 1
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return int(mod.main())


def run_gui() -> int:
    from gui.debug_visualization_runner import DebuggerVisualizationRunner

    print("Launching debug GUI...")
    print(f"  Watch v={WATCH_V} (cyan outline on oracle query)")
    print(f"  Expect u={STORY_U} as magenta virtual wall when g is high")
    print(f"  Auto-pauses when h drops on the watched cell")
    print("  Controls: Space=play/pause  Right=step  Left=back  R=reset  Esc=quit")
    print("  (Use CPython here — pygame is required)")

    runner = DebuggerVisualizationRunner(
        width=1200, height=800, cell_size=28, watch_pos=WATCH_V
    )
    runner.load_map(os.path.join(REPO_ROOT, MAP_FILE))
    runner.set_start_goal(START, GOAL)
    runner.run(MxbaeStarLE)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Open-as-wall reopen / h-drop demo")
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Open the debug GUI (graphic professor demo).",
    )
    parser.add_argument(
        "--frames",
        action="store_true",
        help="Write Frame A/B PNGs (same as scripts/demo_hdrop_frames.py).",
    )
    args = parser.parse_args()
    if args.frames:
        code = run_frames()
    elif args.gui:
        code = run_gui()
    else:
        code = run_headless()
    sys.exit(code)


if __name__ == "__main__":
    main()
