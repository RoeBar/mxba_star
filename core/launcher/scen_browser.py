"""Browse maps/ and the matching Moving AI .scen / .3dscen files.

Coordinate convention matches the rest of the project:
- 2D library / algorithm positions are (row, col).
- .scen files store x then y, i.e. (col, row).
- 3D positions stay (x, y, z) as in the .3dscen file.
"""

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.launcher.library import PROJECT_ROOT
from core.scen_parser import ScenParser

MAP_EXTENSIONS = (".map", ".3dmap")
Coord = Tuple[int, ...]


@dataclass
class MapInfo:
    """One map file under maps/<type>/."""

    map_type: str
    map_rel: str
    is_3d: bool

    @property
    def map_name(self) -> str:
        return os.path.basename(self.map_rel)

    @property
    def map_path(self) -> str:
        return os.path.join(PROJECT_ROOT, self.map_rel)


@dataclass
class ScenEntry:
    """One start/goal pair from a .scen file, in library coordinates."""

    id: int
    start: Coord
    goal: Coord
    optimal_cost: float
    is_3d: bool

    def label(self) -> str:
        cost = self.optimal_cost
        cost_s = f"{cost:.2f}".rstrip("0").rstrip(".")
        return f"#{self.id}  {self.start} -> {self.goal}  cost {cost_s}"


def list_map_types() -> List[str]:
    """Directory names under maps/ that contain map files."""
    maps_dir = os.path.join(PROJECT_ROOT, "maps")
    if not os.path.isdir(maps_dir):
        return []

    types: List[str] = []
    for name in sorted(os.listdir(maps_dir), key=str.lower):
        path = os.path.join(maps_dir, name)
        if os.path.isdir(path) and list_maps(name):
            types.append(name)
    return types


def list_maps(map_type: str) -> List[MapInfo]:
    """Map files for a type, skipping *scan* / *scen* folders."""
    base_dir = os.path.join(PROJECT_ROOT, "maps", map_type)
    if not os.path.isdir(base_dir):
        return []

    results: List[MapInfo] = []
    for root, dirs, files in os.walk(base_dir):
        dirs[:] = [
            d for d in dirs
            if "scan" not in d.lower() and "scen" not in d.lower()
        ]
        for name in files:
            if not name.endswith(MAP_EXTENSIONS):
                continue
            abs_path = os.path.join(root, name)
            rel = os.path.relpath(abs_path, PROJECT_ROOT).replace("\\", "/")
            results.append(MapInfo(
                map_type=map_type,
                map_rel=rel,
                is_3d=name.endswith(".3dmap"),
            ))
    results.sort(key=lambda m: m.map_name.lower())
    return results


def find_map_info(map_rel: str) -> Optional[MapInfo]:
    """Look up a repo-relative map path."""
    rel = map_rel.replace("\\", "/")
    parts = rel.split("/")
    if len(parts) < 2 or parts[0] != "maps":
        return None
    map_type = parts[1]
    for info in list_maps(map_type):
        if info.map_rel == rel:
            return info
    if os.path.isfile(os.path.join(PROJECT_ROOT, rel)):
        return MapInfo(
            map_type=map_type,
            map_rel=rel,
            is_3d=rel.endswith(".3dmap"),
        )
    return None


def resolve_scen_path(map_rel: str) -> Optional[str]:
    """maps/dao/dao_maps/lak304d.map -> maps/dao/dao_scan/lak304d.map.scen."""
    abs_map = os.path.join(PROJECT_ROOT, map_rel.replace("\\", "/"))
    map_file = os.path.basename(abs_map)
    parent = os.path.dirname(abs_map)
    type_dir = os.path.dirname(parent)
    if not os.path.isdir(type_dir):
        return None

    folder = os.path.basename(parent)
    lower = folder.lower()
    if lower.endswith("_maps"):
        scan_name = folder[:-5] + "_scan"
    elif lower.endswith("_map"):
        scan_name = folder[:-4] + "_scan"
    else:
        scan_name = folder + "_scan"

    candidates_dirs = [
        os.path.join(type_dir, scan_name),
        os.path.join(type_dir, folder.replace("map", "scan")),
        os.path.join(type_dir, folder.replace("maps", "scan")),
    ]
    for sub in os.listdir(type_dir):
        sub_path = os.path.join(type_dir, sub)
        if os.path.isdir(sub_path) and ("scan" in sub.lower() or "scen" in sub.lower()):
            candidates_dirs.append(sub_path)

    scen_names = [
        map_file + ".scen",
        map_file + ".3dscen",
        map_file.replace(".3dmap", ".3dscen"),
        map_file.replace(".map", ".map.scen"),
    ]
    seen = set()
    for scen_dir in candidates_dirs:
        if scen_dir in seen or not os.path.isdir(scen_dir):
            continue
        seen.add(scen_dir)
        for name in scen_names:
            path = os.path.join(scen_dir, name)
            if os.path.isfile(path):
                return path
    return None


def _to_library_coords(raw: dict) -> Tuple[Coord, Coord]:
    if raw.get("is_3d"):
        start = (raw["start_col"], raw["start_row"], raw["start_z"])
        goal = (raw["goal_col"], raw["goal_row"], raw["goal_z"])
    else:
        start = (raw["start_row"], raw["start_col"])
        goal = (raw["goal_row"], raw["goal_col"])
    return start, goal


def load_scen_entries(
    map_rel: str,
    min_cost: Optional[float] = None,
    max_cost: Optional[float] = None,
) -> List[ScenEntry]:
    """Parse the map's scenario file. Missing file -> empty list."""
    path = resolve_scen_path(map_rel)
    if path is None:
        return []

    try:
        raw_list = ScenParser.parse(path)
    except (OSError, ValueError) as exc:
        print(f"[launcher] Failed to parse {path}: {exc}")
        return []

    entries: List[ScenEntry] = []
    for raw in raw_list:
        cost = float(raw["optimal_cost"])
        if min_cost is not None and cost < min_cost:
            continue
        if max_cost is not None and cost > max_cost:
            continue
        start, goal = _to_library_coords(raw)
        entries.append(ScenEntry(
            id=int(raw["id"]),
            start=start,
            goal=goal,
            optimal_cost=cost,
            is_3d=bool(raw.get("is_3d")),
        ))
    return entries
