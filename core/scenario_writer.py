import csv
import os
from typing import List, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENARIO_LISTS_DIR = "tests/scenario_lists"

ScenarioPair = Tuple[Tuple[int, int], Tuple[int, int]]


def relative_map_path(map_path: str) -> str:
    """Repo-root-relative path with forward slashes."""
    if os.path.isabs(map_path):
        return os.path.relpath(map_path, PROJECT_ROOT).replace("\\", "/")
    return map_path.replace("\\", "/")


def format_coord(pos: Tuple[int, int]) -> str:
    """Format (row, col) for benchmark list CSV."""
    return f"{pos[0]}_{pos[1]}"


def default_scenario_csv_path(map_basename: str) -> str:
    """Default output path under tests/scenario_lists/."""
    name = os.path.splitext(map_basename)[0]
    return os.path.join(PROJECT_ROOT, SCENARIO_LISTS_DIR, f"{name}_scenarios.csv")


def write_scenario_csv(
    map_rel_path: str,
    scenarios: List[ScenarioPair],
    output_path: str,
) -> None:
    """Write a map-specific scenario list CSV for the resumable benchmark runner."""
    if not scenarios:
        raise ValueError("At least one scenario is required.")

    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    map_rel_path = map_rel_path.replace("\\", "/")

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        f.write("# Custom scenario list for core/benchmark/resumable.py --list-file\n")
        f.write("# Format: map_file,start,goal\n")
        f.write("# - map_file: relative path from repo root\n")
        f.write("# - start/goal: underscore-separated coordinates (row_col for 2D)\n")
        f.write("# - Lines starting with # are comments and will be skipped\n")
        writer = csv.writer(f)
        writer.writerow(["map_file", "start", "goal"])
        for start, goal in scenarios:
            writer.writerow([
                map_rel_path,
                format_coord(start),
                format_coord(goal),
            ])
