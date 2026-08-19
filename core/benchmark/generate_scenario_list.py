"""
Randomly sample maps and scenarios from maps/ and write a benchmark list CSV.

Usage (from repo root):
  python core/benchmark/generate_scenario_list.py --map-types random maze \\
      --maps-per-type 5 --scenarios-per-map 10
  # Optional cost band (defaults: min 120, max 250):
  python core/benchmark/generate_scenario_list.py --map-types random --maps-per-type 3 \\
      --scenarios-per-map 5 --min-cost 100 --max-cost 200
"""

import argparse
import csv
import os
import random
import sys
from typing import Any, Dict, List, Optional, Tuple

# Path setup before repo-root imports
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.scen_parser import ScenParser

MAP_EXTENSIONS = (".map", ".3dmap", ".vxl")
CSV_FIELDNAMES = ["map_file", "start", "goal"]
# Default output directory for auto-generated scenario list CSVs
SCENARIO_LISTS_DIR = os.path.join("tests", "scenario_lists")


def discover_directories(map_type: str) -> Tuple[Optional[str], Optional[str]]:
    """Find map and scenario subdirectories under maps/<map_type>/."""
    base_dir = os.path.join(PROJECT_ROOT, "maps", map_type)
    map_dir: Optional[str] = None
    scen_dir: Optional[str] = None

    if not os.path.exists(base_dir):
        return None, None

    for sub in os.listdir(base_dir):
        sub_path = os.path.join(base_dir, sub)
        if not os.path.isdir(sub_path):
            continue
        sub_lower = sub.lower()
        if "map" in sub_lower:
            map_dir = sub_path
        elif "scan" in sub_lower or "scen" in sub_lower:
            scen_dir = sub_path

    return map_dir, scen_dir


def list_map_files(map_dir: str) -> List[str]:
    """Return map filenames with supported extensions in map_dir."""
    return sorted(
        f
        for f in os.listdir(map_dir)
        if f.endswith(MAP_EXTENSIONS)
    )


def find_scenario_path(scen_dir: str, map_file: str) -> Optional[str]:
    """Resolve scenario file path for a map filename (same order as benchmark.py)."""
    candidates = [
        map_file + ".scen",
        map_file + ".3dscen",
        map_file.replace(".3dmap", ".3dscen"),
    ]
    for name in candidates:
        path = os.path.join(scen_dir, name)
        if os.path.exists(path):
            return path
    return None


def relative_map_path(map_path: str) -> str:
    """Repo-root-relative path with forward slashes."""
    return os.path.relpath(map_path, PROJECT_ROOT).replace("\\", "/")


def format_coords(scen: Dict[str, Any]) -> Tuple[str, str]:
    """Format start/goal strings for benchmark list CSV."""
    if scen["is_3d"]:
        start = f"{scen['start_col']}_{scen['start_row']}_{scen['start_z']}"
        goal = f"{scen['goal_col']}_{scen['goal_row']}_{scen['goal_z']}"
    else:
        start = f"{scen['start_row']}_{scen['start_col']}"
        goal = f"{scen['goal_row']}_{scen['goal_col']}"
    return start, goal


def resolve_output_path(explicit_output: Optional[str], args: argparse.Namespace) -> str:
    """Absolute path for the output CSV."""
    if explicit_output:
        path = explicit_output
        if not os.path.isabs(path):
            path = os.path.join(PROJECT_ROOT, path)
        return path

    filename = (
        f"scenarios_{'-'.join(args.map_types)}"
        f"_min{int(args.min_cost)}_max{int(args.max_cost)}"
        f"_{args.maps_per_type}m_{args.scenarios_per_map}s.csv"
    )
    return os.path.join(PROJECT_ROOT, SCENARIO_LISTS_DIR, filename)


def display_path(abs_path: str) -> str:
    """Prefer repo-relative path in console output."""
    try:
        rel = os.path.relpath(abs_path, PROJECT_ROOT)
        if not rel.startswith(".."):
            return rel.replace("\\", "/")
    except ValueError:
        pass
    return abs_path.replace("\\", "/")


def filter_by_cost(
    scenarios: List[Dict[str, Any]],
    min_cost: float,
    max_cost: float,
) -> List[Dict[str, Any]]:
    """Keep scenarios whose optimal_cost is within [min_cost, max_cost]."""
    return [
        s for s in scenarios
        if min_cost <= s["optimal_cost"] <= max_cost
    ]


def sample_maps(
    map_type: str,
    map_dir: str,
    scen_dir: str,
    maps_per_type: int,
    scenarios_per_map: int,
    min_cost: float,
    max_cost: float,
) -> Tuple[List[Dict[str, str]], Dict[str, int]]:
    """
    Sample maps and scenarios for one map type.
    Returns (rows, stats) where stats has keys: found, selected, scenarios.
    """
    stats = {"found": 0, "selected": 0, "scenarios": 0}
    rows: List[Dict[str, str]] = []

    available_maps = list_map_files(map_dir)
    stats["found"] = len(available_maps)

    if not available_maps:
        print(f"[!] No map files in {display_path(map_dir)} for map type '{map_type}'.")
        return rows, stats

    k = min(maps_per_type, len(available_maps))
    if k < maps_per_type:
        print(
            f"[!] Map type '{map_type}': only {len(available_maps)} map(s) available, "
            f"requested {maps_per_type}. Sampling all {k}."
        )

    selected_maps = random.sample(available_maps, k)
    stats["selected"] = k

    for map_file in selected_maps:
        map_path = os.path.join(map_dir, map_file)
        map_file_rel = relative_map_path(map_path)

        scen_path = find_scenario_path(scen_dir, map_file)
        if not scen_path:
            print(
                f"[!] Skipping '{map_file}': no scenario file in "
                f"{display_path(scen_dir)}."
            )
            continue

        scenarios = ScenParser.parse(scen_path)
        filtered = filter_by_cost(scenarios, min_cost, max_cost)

        if not filtered:
            print(
                f"[!] Skipping '{map_file}': 0 scenarios with "
                f"optimal_cost in [{min_cost}, {max_cost}]."
            )
            continue

        n = min(scenarios_per_map, len(filtered))
        if n < scenarios_per_map:
            print(
                f"[!] Map '{map_file}': only {len(filtered)} scenario(s) in "
                f"[{min_cost}, {max_cost}], requested {scenarios_per_map}. Taking all {n}."
            )

        sampled = random.sample(filtered, n)
        for scen in sampled:
            start, goal = format_coords(scen)
            rows.append(
                {"map_file": map_file_rel, "start": start, "goal": goal}
            )
            stats["scenarios"] += 1

    return rows, stats


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sample maps/scenarios and write a benchmark list CSV.",
    )
    parser.add_argument(
        "--map-types",
        nargs="+",
        required=True,
        metavar="TYPE",
        help="Map type directory names under maps/ (e.g. random maze room).",
    )
    parser.add_argument(
        "--maps-per-type",
        type=int,
        required=True,
        help="Number of unique map files to sample per map type.",
    )
    parser.add_argument(
        "--scenarios-per-map",
        type=int,
        required=True,
        help="Number of unique scenarios to sample per selected map.",
    )
    parser.add_argument(
        "--min-cost",
        type=float,
        default=120.0,
        help="Minimum optimal_cost for a scenario to be eligible (default: 120).",
    )
    parser.add_argument(
        "--max-cost",
        type=float,
        default=250.0,
        help="Maximum optimal_cost for a scenario to be eligible (default: 250).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output CSV path (default: auto-generated under tests/scenario_lists/).",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.maps_per_type < 1:
        print("[!] --maps-per-type must be >= 1.")
        return 1
    if args.scenarios_per_map < 1:
        print("[!] --scenarios-per-map must be >= 1.")
        return 1
    if args.min_cost > args.max_cost:
        print("[!] --min-cost must be <= --max-cost.")
        return 1

    all_rows: List[Dict[str, str]] = []
    type_summaries: List[str] = []

    for map_type in args.map_types:
        map_dir, scen_dir = discover_directories(map_type)
        if not map_dir or not scen_dir:
            print(
                f"[!] Could not find map/scenario directories for map type "
                f"'{map_type}' under maps/{map_type}/. Skipping."
            )
            continue

        rows, stats = sample_maps(
            map_type,
            map_dir,
            scen_dir,
            args.maps_per_type,
            args.scenarios_per_map,
            args.min_cost,
            args.max_cost,
        )
        all_rows.extend(rows)
        type_summaries.append(
            f"  {map_type}: {stats['found']} maps found, "
            f"{stats['selected']} selected, {stats['scenarios']} scenarios"
        )

    if not all_rows:
        print("\n[!] No scenarios sampled. CSV was not written.")
        return 1

    output_path = resolve_output_path(args.output, args)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_rows)

    print("\n========== Scenario list generated ==========")
    print(f"  Cost band: [{args.min_cost}, {args.max_cost}]")
    for line in type_summaries:
        print(line)
    print(f"\nTotal scenarios written: {len(all_rows)}")
    print(f"Saved to: {display_path(output_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
