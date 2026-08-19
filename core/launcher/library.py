"""Saved launcher scenarios: a map, a start/goal pair, and a free-text note.

The library lives in tests/scenario_lists/library.json so it sits next to the
benchmark scenario CSVs. The launcher GUI can add, edit, and delete entries.
"""

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIBRARY_PATH = os.path.join(PROJECT_ROOT, "tests", "scenario_lists", "library.json")

Coord = Tuple[int, ...]


@dataclass
class Scenario:
    """One saved pathfinding instance."""

    name: str
    map_file: str
    start: Coord
    goal: Coord
    algorithm: str = "MxbaMG"
    watch_node: Optional[Tuple[int, int]] = None
    note: str = ""

    @property
    def is_3d(self) -> bool:
        """3D is inferred from coordinate length, as the runners do."""
        return len(self.start) == 3

    @property
    def map_name(self) -> str:
        return os.path.basename(self.map_file)

    @property
    def map_path(self) -> str:
        """Absolute path, so the launcher works from any working directory."""
        if os.path.isabs(self.map_file):
            return self.map_file
        return os.path.join(PROJECT_ROOT, self.map_file)

    def exists(self) -> bool:
        return os.path.isfile(self.map_path)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "map_file": self.map_file.replace("\\", "/"),
            "start": list(self.start),
            "goal": list(self.goal),
            "algorithm": self.algorithm,
            "watch_node": list(self.watch_node) if self.watch_node else None,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Scenario":
        start = tuple(int(v) for v in raw["start"])
        goal = tuple(int(v) for v in raw["goal"])
        if len(start) != len(goal):
            raise ValueError(
                f"Scenario {raw.get('name', '?')!r}: start and goal must have the "
                f"same number of coordinates (got {len(start)} and {len(goal)})."
            )

        watch = raw.get("watch_node")
        watch_node = tuple(int(v) for v in watch) if watch else None

        return cls(
            name=raw.get("name") or os.path.basename(raw["map_file"]),
            map_file=raw["map_file"].replace("\\", "/"),
            start=start,
            goal=goal,
            algorithm=raw.get("algorithm") or "MxbaMG",
            watch_node=watch_node,
            note=raw.get("note") or "",
        )


@dataclass
class Library:
    """The scenario list plus the file it came from."""

    scenarios: List[Scenario] = field(default_factory=list)
    path: str = LIBRARY_PATH

    def __len__(self) -> int:
        return len(self.scenarios)


def load_library(path: str = LIBRARY_PATH) -> Library:
    """Read the scenario library, returning an empty one if the file is absent."""
    if not os.path.isfile(path):
        print(f"[launcher] No scenario library at {path}; starting empty.")
        return Library(scenarios=[], path=path)

    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    scenarios: List[Scenario] = []
    for entry in raw.get("scenarios", []):
        try:
            scenarios.append(Scenario.from_dict(entry))
        except (KeyError, TypeError, ValueError) as exc:
            print(f"[launcher] Skipping malformed scenario entry: {exc}")

    missing = [s.name for s in scenarios if not s.exists()]
    if missing:
        print(f"[launcher] {len(missing)} scenario(s) point at a missing map: {', '.join(missing)}")

    return Library(scenarios=scenarios, path=path)


def save_library(library: Library) -> None:
    """Write the library back to disk, preserving entry order."""
    parent = os.path.dirname(library.path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    payload = {"scenarios": [s.to_dict() for s in library.scenarios]}
    with open(library.path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
