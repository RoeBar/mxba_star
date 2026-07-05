"""
Crop a rectangular region from a 2D .map file and optionally write a scenario CSV.

Coordinates use project convention: (row, col).
"""

import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.map_loader import crop_map_file, remap_position
from core.scenario_writer import default_scenario_csv_path, relative_map_path, write_scenario_csv


def _parse_coord(value: str) -> tuple[int, int]:
    parts = value.split(",")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"Expected row,col, got {value!r}")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid coordinate {value!r}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crop a rectangular region from a Moving AI Lab .map file."
    )
    parser.add_argument("--input", required=True, help="Source .map path (relative to repo root)")
    parser.add_argument("--output", required=True, help="Destination .map path (relative to repo root)")
    parser.add_argument("--row-min", type=int, required=True)
    parser.add_argument("--row-max", type=int, required=True)
    parser.add_argument("--col-min", type=int, required=True)
    parser.add_argument("--col-max", type=int, required=True)
    parser.add_argument("--start", type=_parse_coord, help="Start position in source map as row,col")
    parser.add_argument("--goal", type=_parse_coord, help="Goal position in source map as row,col")
    parser.add_argument(
        "--scenario-out",
        help="Scenario CSV output path (default: tests/scenario_lists/<basename>_scenarios.csv)",
    )
    args = parser.parse_args()

    input_path = os.path.join(PROJECT_ROOT, args.input)
    output_path = os.path.join(PROJECT_ROOT, args.output)

    cropped = crop_map_file(
        input_path,
        output_path,
        args.row_min,
        args.row_max,
        args.col_min,
        args.col_max,
    )
    rows = len(cropped)
    cols = len(cropped[0]) if cropped else 0
    print(f"Cropped map saved: {args.output} ({rows}x{cols})")

    if args.start is not None or args.goal is not None:
        if args.start is None or args.goal is None:
            parser.error("Both --start and --goal are required to write a scenario CSV.")

        new_start = remap_position(args.start, args.row_min, args.col_min)
        new_goal = remap_position(args.goal, args.row_min, args.col_min)

        scenario_out = args.scenario_out
        if scenario_out is None:
            scenario_out = default_scenario_csv_path(os.path.basename(args.output))
        elif not os.path.isabs(scenario_out):
            scenario_out = os.path.join(PROJECT_ROOT, scenario_out)

        write_scenario_csv(
            relative_map_path(args.output),
            [(new_start, new_goal)],
            scenario_out,
        )
        rel_scenario = os.path.relpath(scenario_out, PROJECT_ROOT).replace("\\", "/")
        print(f"Scenario CSV saved: {rel_scenario}")
        print(f"  start {args.start} -> {new_start}")
        print(f"  goal  {args.goal} -> {new_goal}")


if __name__ == "__main__":
    main()
