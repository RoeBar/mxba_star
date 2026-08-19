"""
Debug tool: automatically detect heuristic inadmissibility during a search.

For a node v with target t, an admissible heuristic must satisfy
    reported_h(v, t) <= true_cost(v, t)
where true_cost is the real shortest-path distance on the actual map.

The MXBA* Oracle can violate this because it (a) stops at the opposing
frontier and returns a meeting-cost estimate (vn.g + opp_node.g) instead of the
true distance, and (b) treats high-level open-list / closed cells as "virtual
walls", inflating the computed distance. Either effect can push reported_h above
the genuine cost, breaking admissibility.

This verifier flags every such case and records
    (position, reported_h, true_h, delta, wall_count, direction, reason_tag)
to the console and to a CSV.

true_h is computed against ALL real map obstacles. Because the real grid is
static, a BFS distance field from each target is computed once and cached, so
every check is O(1).

Usage (mirrors core.debug.heuristic_watch.HeuristicWatch):
    from core.debug.admissibility_verifier import AdmissibilityVerifier
    AdmissibilityVerifier.enable(grid, rows, cols, depth, is_3d)
    ... run search ...
    AdmissibilityVerifier.dump()
    AdmissibilityVerifier.to_csv("tests/admissibility_violations.csv")
    AdmissibilityVerifier.disable()

When disabled (the default) every hook is a cheap no-op, so this adds no
measurable overhead to benchmark runs.
"""
import csv
import math
from collections import deque
from typing import Dict, List, Optional, Tuple


class AdmissibilityVerifier:
    """Module-level singleton state (all attributes/methods are class-level)."""

    enabled: bool = False

    # Real-map context (set on enable()).
    grid = None
    is_3d: bool = False
    rows: int = 0
    cols: int = 0
    depth: int = 0

    # Cache of BFS distance fields, keyed by target position.
    _dist_fields: Dict[Tuple[int, ...], Dict[Tuple[int, ...], int]] = {}

    # Results.
    violations: List[dict] = []
    checks: int = 0
    flagged: int = 0

    # Config.
    sample_every_n: int = 1
    max_checks: Optional[int] = None
    ignore_inf: bool = True

    @classmethod
    def enable(
        cls,
        grid,
        rows: int,
        cols: int,
        depth: int,
        is_3d: bool,
        sample_every_n: int = 1,
        max_checks: Optional[int] = None,
        ignore_inf: bool = True,
    ) -> None:
        cls.enabled = True
        cls.grid = grid
        cls.rows = rows
        cls.cols = cols
        cls.depth = depth
        cls.is_3d = is_3d
        cls.sample_every_n = max(1, sample_every_n)
        cls.max_checks = max_checks
        cls.ignore_inf = ignore_inf
        cls._dist_fields = {}
        cls.violations = []
        cls.checks = 0
        cls.flagged = 0

    @classmethod
    def disable(cls) -> None:
        cls.enabled = False
        cls.grid = None
        cls._dist_fields = {}

    @classmethod
    def clear(cls) -> None:
        cls.violations = []
        cls.checks = 0
        cls.flagged = 0

    @classmethod
    def is_enabled(cls) -> bool:
        return cls.enabled

    @classmethod
    def _is_obstacle(cls, position: Tuple[int, ...]) -> bool:
        """Real-map obstacle test (no sensing cost, read-only)."""
        if cls.is_3d:
            x, y, z = position
            index = z * (cls.cols * cls.rows) + y * cls.cols + x
            return cls.grid[index] != 0
        r, c = position
        return cls.grid[r][c] != 0

    @classmethod
    def _neighbors(cls, position: Tuple[int, ...]) -> List[Tuple[int, ...]]:
        if cls.is_3d:
            x, y, z = position
            offsets = ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1))
            result = []
            for dx, dy, dz in offsets:
                nx, ny, nz = x + dx, y + dy, z + dz
                if 0 <= nx < cls.cols and 0 <= ny < cls.rows and 0 <= nz < cls.depth:
                    result.append((nx, ny, nz))
            return result
        r, c = position
        offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))
        result = []
        for dr, dc in offsets:
            nr, nc = r + dr, c + dc
            if 0 <= nr < cls.rows and 0 <= nc < cls.cols:
                result.append((nr, nc))
        return result

    @classmethod
    def _dist_field(cls, target_pos: Tuple[int, ...]) -> Dict[Tuple[int, ...], int]:
        """BFS distance field from target over the real grid (cached per target).

        Grids are unweighted (every edge costs 1), so BFS yields exact shortest
        path distances. Returns a dict {position: distance}; unreachable cells
        are simply absent.
        """
        cached = cls._dist_fields.get(target_pos)
        if cached is not None:
            return cached

        dist: Dict[Tuple[int, ...], int] = {}
        if cls.grid is None or cls._is_obstacle(target_pos):
            cls._dist_fields[target_pos] = dist
            return dist

        dist[target_pos] = 0
        queue = deque((target_pos,))
        while queue:
            current = queue.popleft()
            d = dist[current] + 1
            for nxt in cls._neighbors(current):
                if nxt in dist:
                    continue
                if cls._is_obstacle(nxt):
                    continue
                dist[nxt] = d
                queue.append(nxt)

        cls._dist_fields[target_pos] = dist
        return dist

    @classmethod
    def true_cost(cls, position: Tuple[int, ...], target_pos: Tuple[int, ...]) -> float:
        """Exact shortest-path cost on the real map, or inf if unreachable."""
        field = cls._dist_field(target_pos)
        return field.get(position, math.inf)

    @classmethod
    def _reason_tag(cls, oracle, source: str) -> str:
        if oracle is None:
            return source
        if getattr(oracle, "_last_collision", None) is not None:
            return "collision_via_opp_frontier"
        wall_list = getattr(oracle, "wall_list", None)
        if wall_list:
            for wall_pos in wall_list:
                if not cls._is_obstacle(wall_pos):
                    return "open_list_virtual_walls"
        return "oracle_other"

    @classmethod
    def _record(
        cls,
        position: Tuple[int, ...],
        reported_h: float,
        target_pos: Tuple[int, ...],
        direction: int,
        wall_count: int,
        source: str,
        oracle=None,
    ) -> Optional[float]:
        """Core check shared by verify() and verify_snapshot().

        Returns the delta (reported_h - true_h), or None if skipped.
        """
        # Skip pruned Oracle results: a negative path_len is an f-based lower
        # bound, not a full heuristic, so it can never overestimate.
        if reported_h is None or (isinstance(reported_h, (int, float)) and reported_h < 0):
            return None
        # An infinite reported_h means the Oracle declared the target
        # unreachable from its (inflated) view; only a violation if the real
        # map actually has a finite path.
        true_h = cls.true_cost(position, target_pos)

        cls.checks += 1
        delta = reported_h - true_h

        # Optionally drop infinite-overestimate cases (Oracle returned Inf):
        # these are still counted as checks, just not recorded/displayed.
        if cls.ignore_inf and reported_h == math.inf:
            return None

        if reported_h > true_h:
            cls.flagged += 1
            cls.violations.append({
                "seq": cls.flagged,
                "position": position,
                "reported_h": reported_h,
                "true_h": true_h,
                "delta": delta,
                "wall_count": wall_count,
                "direction": "Fwd" if direction == 0 else "Back",
                "reason_tag": cls._reason_tag(oracle, source),
                "source": source,
            })
        return delta

    @classmethod
    def verify(
        cls,
        position: Tuple[int, ...],
        reported_h: float,
        target_pos: Tuple[int, ...],
        direction: int,
        wall_count: int,
        source: str = "oracle",
        oracle=None,
    ) -> None:
        """Live hook called from calc_h. No-op when disabled."""
        if not cls.enabled:
            return
        if cls.max_checks is not None and cls.checks >= cls.max_checks:
            return
        if cls.sample_every_n > 1 and (cls.checks % cls.sample_every_n) != 0:
            # Count the skipped check so sampling stays uniform.
            cls.checks += 1
            return
        cls._record(position, reported_h, target_pos, direction, wall_count, source, oracle)

    @classmethod
    def verify_snapshot(cls, algo, cells: List[Tuple[int, ...]]) -> List[dict]:
        """Frozen-snapshot probe: re-run the Oracle for arbitrary cells.

        Uses the algorithm's CURRENT state (known walls, opposing frontier,
        high-level open list) via algo.get_low_level(), computing reported_h for
        each cell and comparing against the real-map true cost. Records any
        violations and returns the per-cell results.
        """
        from core.data_structures.Node import Node

        if not cls.enabled:
            return []

        direction = getattr(algo, "direction", 0)
        if direction == 1:
            target_pos = algo.start_pos
        else:
            target_pos = algo.goal_pos

        wall_count = len(getattr(algo, "wall_list", ()) or ())
        target_node = Node(target_pos)

        results: List[dict] = []
        for cell in cells:
            oracle = algo.get_low_level()
            reported_h, _ = oracle.search(Node(cell), target_node, 0, math.inf)
            delta = cls._record(
                cell, reported_h, target_pos, direction, wall_count, "snapshot", oracle
            )
            results.append({
                "position": cell,
                "reported_h": reported_h,
                "true_h": cls.true_cost(cell, target_pos),
                "delta": delta,
            })
        return results

    @staticmethod
    def _fmt(value) -> str:
        if value is None:
            return "None"
        if isinstance(value, float) and value == math.inf:
            return "Inf"
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    @classmethod
    def dump(cls, top_n: int = 10) -> None:
        print("\n=== AdmissibilityVerifier ===")
        print(f"checks={cls.checks}  violations={cls.flagged}")
        if not cls.violations:
            print("(no admissibility violations detected)")
            print("=" * 40)
            return

        ordered = sorted(cls.violations, key=lambda v: v["delta"], reverse=True)
        print(f"Top {min(top_n, len(ordered))} violations by delta:")
        for v in ordered[:top_n]:
            print(
                f"  {v['position']}  reported_h={cls._fmt(v['reported_h'])}"
                f"  true_h={cls._fmt(v['true_h'])}  delta={cls._fmt(v['delta'])}"
                f"  walls={v['wall_count']}  dir={v['direction']}"
                f"  reason={v['reason_tag']}"
            )
        print("=" * 40)

    @classmethod
    def to_csv(cls, path: str) -> None:
        fieldnames = [
            "position", "reported_h", "true_h", "delta",
            "wall_count", "direction", "reason_tag", "source", "seq",
        ]
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for v in cls.violations:
                writer.writerow({
                    "position": v["position"],
                    "reported_h": cls._fmt(v["reported_h"]),
                    "true_h": cls._fmt(v["true_h"]),
                    "delta": cls._fmt(v["delta"]),
                    "wall_count": v["wall_count"],
                    "direction": v["direction"],
                    "reason_tag": v["reason_tag"],
                    "source": v["source"],
                    "seq": v["seq"],
                })
        print(f"[AdmissibilityVerifier] wrote {len(cls.violations)} violations to {path}")
