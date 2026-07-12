"""
Capture two professor screenshots for the open-as-wall h-drop story.

Frame A (high h): calc_h(v) with large g — x is a virtual wall, oracle path avoids x.
Frame B (low h):  later calc_h(v) with smaller g — x is on the oracle path, h dropped.

Uses reopen_demo_tiny.map story:
  v=(14,21)  x=(13,21)  g 14->10  h 36->34

Usage (CPython + pygame, from repo root):
    python scripts/demo_hdrop_frames.py

Writes:
    tests/demo_frames/hdrop_frame_A_high_h.png
    tests/demo_frames/hdrop_frame_B_low_h.png
"""

from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid
from gui.visualization_runner import COLORS

MAP_FILE = "maps/custom/custom_map/reopen_demo_tiny.map"
START = (15, 12)
GOAL = (25, 12)
WATCH_V = (14, 21)
STORY_X = (13, 21)

OUT_DIR = os.path.join(REPO_ROOT, "tests", "demo_frames")
FRAME_A_PATH = os.path.join(OUT_DIR, "hdrop_frame_A_high_h.png")
FRAME_B_PATH = os.path.join(OUT_DIR, "hdrop_frame_B_low_h.png")

Pos = Tuple[int, ...]
Snapshot = Dict


def _open_positions(open_list) -> Set[Pos]:
    if open_list is None:
        return set()
    return set(getattr(open_list, "_hash", {}).keys())


def _closed_positions(closed) -> Set[Pos]:
    if closed is None:
        return set()
    return set(closed.keys())


class FrameCaptureLE(MxbaeStarLE):
    """Records oracle snapshots for watched v until Frame A and B are found."""

    def __init__(self, *args, watch_v: Pos = WATCH_V, story_x: Pos = STORY_X, **kwargs):
        super().__init__(*args, **kwargs)
        self.watch_v = watch_v
        self.story_x = story_x
        self.frame_a: Optional[Snapshot] = None
        self.frame_b: Optional[Snapshot] = None
        self._stop_after_b = False

    def _hl_snapshot(self) -> dict:
        return {
            "open_f": _open_positions(getattr(self, "open_f", None)),
            "open_b": _open_positions(getattr(self, "open_b", None)),
            "closed_f": _closed_positions(getattr(self, "closed_f", None)),
            "closed_b": _closed_positions(getattr(self, "closed_b", None)),
            "wall_list": set(getattr(self, "wall_list", set())),
        }

    def calc_h(self, v1: Node, v2: Node) -> float:
        self.latest_oracle_query = None
        h = super().calc_h(v1, v2)
        if self._stop_after_b:
            return h
        if v1.position != self.watch_v:
            return h
        if self.latest_oracle_query is None:
            return h
        if h is None or h == math.inf:
            return h

        path = list(self.latest_oracle_path or [])
        path_set = set(path)
        blocked = set(self.latest_oracle_open_blocked or set())
        snap: Snapshot = {
            "pos": v1.position,
            "g": v1.g,
            "h": float(h) if h >= 0 else float(-h),
            "open_blocked": blocked,
            "path": path,
            **self._hl_snapshot(),
        }

        x = self.story_x
        if self.frame_a is None:
            if x in blocked and x not in path_set:
                self.frame_a = snap
                print(
                    f"[capture] Frame A: v={snap['pos']} g={snap['g']} h={snap['h']} "
                    f"x={x} VIRTUAL WALL (path avoids x)",
                    flush=True,
                )
            return h

        a = self.frame_a
        if (
            snap["g"] is not None
            and a["g"] is not None
            and snap["g"] < a["g"]
            and snap["h"] < a["h"]
            and x not in blocked
            and x in path_set
        ):
            self.frame_b = snap
            self._stop_after_b = True
            print(
                f"[capture] Frame B: v={snap['pos']} g={snap['g']} h={snap['h']} "
                f"x={x} on oracle path (h dropped)",
                flush=True,
            )
            # Abort the search early — frames are enough for screenshots.
            raise _FramesCaptured()
        return h


class _FramesCaptured(Exception):
    """Stop search once both frames are recorded."""


def capture_frames(grid, dims) -> Tuple[Snapshot, Snapshot]:
    algo = FrameCaptureLE(grid, START, GOAL, dims, watch_v=WATCH_V, story_x=STORY_X)
    algo.visualize = False
    try:
        gen = algo.search(Node(START), Node(GOAL))
        while True:
            next(gen)
    except _FramesCaptured:
        pass
    except StopIteration:
        pass
    except Exception as e:  # noqa: BLE001 — reopen after frames is OK
        if algo.frame_a is not None and algo.frame_b is not None:
            print(f"[capture] search ended after frames ({type(e).__name__}: {e})", flush=True)
        else:
            raise

    if algo.frame_a is None or algo.frame_b is None:
        raise RuntimeError(
            f"Failed to capture both frames "
            f"(A={'yes' if algo.frame_a else 'no'}, B={'yes' if algo.frame_b else 'no'})"
        )

    a, b = algo.frame_a, algo.frame_b
    assert STORY_X in a["open_blocked"] and STORY_X not in set(a["path"])
    assert STORY_X not in b["open_blocked"] and STORY_X in set(b["path"])
    assert b["g"] < a["g"] and b["h"] < a["h"]
    return a, b


def _cell_rect(col: int, row: int, cell: float, cam_x: float, cam_y: float, pad: float):
    x = int(col * cell + cam_x)
    y = int(row * cell + cam_y)
    w = max(1, int(cell - pad))
    return pygame.Rect(x, y, w, w)


def render_frame(
    grid: List[List[int]],
    snap: Snapshot,
    *,
    caption: str,
    highlight_x: Pos,
    out_path: str,
    width: int = 1200,
    height: int = 800,
) -> None:
    rows = len(grid)
    cols = len(grid[0])
    panel_w = 320
    map_w = width - panel_w
    map_h = height

    cell = max(1.0, min(40.0, min(map_w / cols, map_h / rows)))
    pad = max(1.0, cell * 0.08)
    map_pw = cols * cell
    map_ph = rows * cell
    cam_x = (map_w - map_pw) / 2
    cam_y = (map_h - map_ph) / 2

    screen = pygame.Surface((width, height))
    screen.fill(COLORS["BG"])
    font = pygame.font.SysFont("Arial", 18)
    font_sm = pygame.font.SysFont("Arial", 15)

    def draw_cell(pos: Pos, color, outline: bool = False, width_px: int = 0):
        r, c = int(pos[0]), int(pos[1])
        rect = _cell_rect(c, r, cell, cam_x, cam_y, pad)
        if outline:
            pygame.draw.rect(screen, color, rect, max(2, int(cell // 8)))
        else:
            pygame.draw.rect(screen, color, rect)
            if width_px:
                pygame.draw.rect(screen, color, rect, width_px)

    # Map walls
    for r in range(rows):
        for c in range(cols):
            if grid[r][c]:
                draw_cell((r, c), COLORS["WALL"])

    # Closed / open
    for pos in snap["closed_f"]:
        draw_cell(pos, COLORS["CLOSED_F"])
    for pos in snap["closed_b"]:
        draw_cell(pos, COLORS["CLOSED_B"])
    both_open = snap["open_f"] & snap["open_b"]
    for pos in snap["open_f"] - both_open:
        draw_cell(pos, COLORS["OPEN_F"])
    for pos in snap["open_b"] - both_open:
        draw_cell(pos, COLORS["OPEN_B"])
    for pos in both_open:
        draw_cell(pos, COLORS["OPEN_FB"])

    # Sensed walls
    for pos in snap["wall_list"]:
        draw_cell(pos, COLORS["WALL_SENSING"])

    # Oracle ghost path
    path = snap["path"]
    if len(path) >= 2:
        points = []
        for pr, pc in path:
            px = int(pc * cell + cam_x + cell / 2)
            py = int(pr * cell + cam_y + cell / 2)
            points.append((px, py))
        pygame.draw.lines(screen, COLORS["GHOST"], False, points, max(2, int(cell / 4)))

    # Virtual walls (open-as-wall)
    for pos in snap["open_blocked"]:
        draw_cell(pos, COLORS["VIRTUAL_WALL"])

    # Start / goal / v / x
    draw_cell(START, COLORS["START"])
    draw_cell(GOAL, COLORS["GOAL"])
    draw_cell(snap["pos"], COLORS["WATCH"], outline=True)
    # Emphasize story x with a thick yellow outline on top of magenta if blocked
    draw_cell(highlight_x, (255, 255, 0), outline=True)

    # Caption bar at top of map area
    bar = pygame.Surface((map_w, 70), pygame.SRCALPHA)
    bar.fill((0, 0, 0, 180))
    screen.blit(bar, (0, 0))
    y = 8
    for line in _wrap(caption, 70):
        surf = font.render(line, True, COLORS["CAPTION"])
        screen.blit(surf, (12, y))
        y += 22

    # Side panel
    panel = pygame.Rect(map_w, 0, panel_w, height)
    pygame.draw.rect(screen, (40, 40, 40), panel)
    pygame.draw.line(screen, COLORS["GRID"], (map_w, 0), (map_w, height))
    lines = [
        "Open-as-wall h-drop",
        f"v (query) = {snap['pos']}",
        f"x (story) = {highlight_x}",
        f"g(v) = {snap['g']}",
        f"h(v) = {snap['h']}",
        f"x virtual wall? {highlight_x in snap['open_blocked']}",
        f"x on oracle path? {highlight_x in set(path)}",
        "",
        "Legend:",
        "Yellow outline = x",
        "Cyan outline = v",
        "Magenta = open-as-wall",
        "Orange line = oracle path",
        "Green/Blue = open F/B",
        "Red/Navy = closed F/B",
    ]
    py = 16
    for line in lines:
        surf = font_sm.render(line, True, COLORS["TEXT"])
        screen.blit(surf, (map_w + 12, py))
        py += 20

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    pygame.image.save(screen, out_path)
    print(f"[render] wrote {out_path}", flush=True)


def _wrap(text: str, width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if len(trial) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def main() -> int:
    pygame.init()
    pygame.font.init()

    map_path = os.path.join(REPO_ROOT, MAP_FILE)
    grid = load_map_to_grid(map_path)
    dims = (len(grid[0]), len(grid))

    print(f"Map {MAP_FILE}  start={START} goal={GOAL}")
    print(f"Watch v={WATCH_V}  story x={STORY_X}")
    print("Capturing Frame A (high h) and Frame B (low h)...", flush=True)

    frame_a, frame_b = capture_frames(grid, dims)

    cap_a = (
        f"Frame A: v g={frame_a['g']}  x={STORY_X} VIRTUAL WALL  "
        f"h={frame_a['h']}  path avoids x"
    )
    cap_b = (
        f"Frame B: v g={frame_b['g']}  x={STORY_X} on oracle path  "
        f"h={frame_b['h']} < {frame_a['h']}"
    )

    render_frame(grid, frame_a, caption=cap_a, highlight_x=STORY_X, out_path=FRAME_A_PATH)
    render_frame(grid, frame_b, caption=cap_b, highlight_x=STORY_X, out_path=FRAME_B_PATH)

    print()
    print(
        f"OK: g {frame_a['g']}->{frame_b['g']}  h {frame_a['h']}->{frame_b['h']}  "
        f"x={STORY_X} wall->path"
    )
    print(f"  {FRAME_A_PATH}")
    print(f"  {FRAME_B_PATH}")
    pygame.quit()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
