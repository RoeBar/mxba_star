"""
Downscale a 2D .map file by block merging and optionally write a scenario CSV.

Coordinates use project convention: (row, col).
"""

import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.map_loader import (
    DOWNSCALE_RULES,
    downscale_grid,
    load_map_to_grid,
    remap_position_after_downscale,
    save_map_to_file,
)
from core.scenario_writer import default_scenario_csv_path, relative_map_path, write_scenario_csv

CUSTOM_MAP_DIR = os.path.join("maps", "custom", "custom_map")


def _parse_coord(value: str) -> tuple[int, int]:
    parts = value.split(",")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"Expected row,col, got {value!r}")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid coordinate {value!r}") from exc


def _default_output_path(input_rel: str, factor: int) -> str:
    stem = os.path.splitext(os.path.basename(input_rel))[0]
    return os.path.join(CUSTOM_MAP_DIR, f"{stem}_scaled{factor}.map")


def _default_scenario_path(output_rel: str) -> str:
    stem = os.path.splitext(os.path.basename(output_rel))[0]
    return os.path.join("tests", "scenario_lists", f"{stem}_scenarios.csv")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Downscale a Moving AI Lab .map file by block merging."
    )
    parser.add_argument("--input", required=True, help="Source .map path (relative to repo root)")
    parser.add_argument(
        "--output",
        help="Destination .map path (default: maps/custom/custom_map/<stem>_scaled<factor>.map)",
    )
    parser.add_argument("--factor", type=int, required=True, help="Shrink factor (>= 2)")
    parser.add_argument(
        "--rule",
        choices=DOWNSCALE_RULES,
        default="any_wall",
        help="How to merge each factor×factor block (default: any_wall)",
    )
    parser.add_argument("--start", type=_parse_coord, help="Start position in source map as row,col")
    parser.add_argument("--goal", type=_parse_coord, help="Goal position in source map as row,col")
    parser.add_argument(
        "--scenario-out",
        help="Scenario CSV output path (default: tests/scenario_lists/<stem>_scaled<factor>_scenarios.csv)",
    )
    args = parser.parse_args()

    if args.factor < 2:
        parser.error("--factor must be >= 2")

    output_rel = args.output or _default_output_path(args.input, args.factor)
    input_path = os.path.join(PROJECT_ROOT, args.input)
    output_path = os.path.join(PROJECT_ROOT, output_rel)

    grid = load_map_to_grid(input_path)
    src_rows = len(grid)
    src_cols = len(grid[0]) if grid else 0

    scaled = downscale_grid(grid, args.factor, rule=args.rule)
    save_map_to_file(scaled, output_path)

    out_rows = len(scaled)
    out_cols = len(scaled[0]) if scaled else 0
    print(f"Downscaled map saved: {output_rel.replace('\\', '/')}")
    print(f"  {src_rows}x{src_cols} -> {out_rows}x{out_cols} (factor={args.factor}, rule={args.rule})")

    if args.start is not None or args.goal is not None:
        if args.start is None or args.goal is None:
            parser.error("Both --start and --goal are required to write a scenario CSV.")

        new_start = remap_position_after_downscale(args.start, args.factor)
        new_goal = remap_position_after_downscale(args.goal, args.factor)

        for label, pos in [("start", new_start), ("goal", new_goal)]:
            r, c = pos
            if scaled[r][c] == 1:
                print(f"Warning: remapped {label} {pos} is on a wall in the downscaled map.")

        scenario_out = args.scenario_out
        if scenario_out is None:
            scenario_out = os.path.join(PROJECT_ROOT, _default_scenario_path(output_rel))
        elif not os.path.isabs(scenario_out):
            scenario_out = os.path.join(PROJECT_ROOT, scenario_out)

        write_scenario_csv(
            relative_map_path(output_rel),
            [(new_start, new_goal)],
            scenario_out,
        )
        rel_scenario = os.path.relpath(scenario_out, PROJECT_ROOT).replace("\\", "/")
        print(f"Scenario CSV saved: {rel_scenario}")
        print(f"  start {args.start} -> {new_start}")
        print(f"  goal  {args.goal} -> {new_goal}")


if __name__ == "__main__":
    main()
