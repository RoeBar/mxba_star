"""
Merge multiple benchmark_raw.csv files (from separate single-algorithm runs)
into one benchmark_summary.txt with the same format as benchmark_resumable.py.

Run from repository root:
    python core/benchmark_summary_from_raw.py \
        --raw tests/benchmark_runs/MXA_only/benchmark_raw.csv \
        --raw tests/benchmark_runs/CustomTie_only/benchmark_raw.csv \
        --output-dir tests/benchmark_runs/MXA_vs_CustomTie
"""

import argparse
import csv
import os
import sys
from collections import defaultdict
from typing import Dict, List

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.benchmark_resumable import (
    CSV_HEADERS,
    discover_algorithm_names,
    load_results_from_raw_csv,
    merge_results,
    write_benchmark_summary,
)


def resolve_path(path: str) -> str:
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


def validate_raw_csv(path: str) -> None:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Raw CSV not found: {path}")
    with open(path, newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"Empty or invalid CSV: {path}")
        missing = [h for h in CSV_HEADERS if h not in reader.fieldnames]
        if missing:
            raise ValueError(
                f"CSV {path} missing columns: {missing}. Expected: {CSV_HEADERS}"
            )


def scenario_count_mismatch_warnings(
    results: Dict[str, Dict[str, Dict]],
    per_file_counts: List[Dict[str, int]],
    raw_paths: List[str],
) -> List[str]:
    warnings: List[str] = []
    all_map_types = set(results.keys())
    for map_type in sorted(all_map_types):
        merged_count = len(results.get(map_type, {}))
        for i, counts in enumerate(per_file_counts):
            file_count = counts.get(map_type, 0)
            if file_count and file_count != merged_count:
                rel = os.path.relpath(raw_paths[i], PROJECT_ROOT)
                warnings.append(
                    f"Scenario count mismatch for {map_type!r}: merged={merged_count}, "
                    f"{rel} has {file_count}"
                )
    return warnings


def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Both raw files should come from the same scenario list. "
        "Pairwise comparison only includes scenarios where both algorithms succeeded.\n\n"
        "Example:\n"
        "  python core/benchmark_summary_from_raw.py \\\n"
        "    --raw tests/benchmark_runs/MXA_run/benchmark_raw.csv \\\n"
        "    --raw tests/benchmark_runs/CustomTie_run/benchmark_raw.csv \\\n"
        "    --output-dir tests/benchmark_runs/MXA_vs_CustomTie"
    )
    parser = argparse.ArgumentParser(
        description="Merge benchmark_raw.csv files into benchmark_summary.txt.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--raw",
        action="append",
        required=True,
        metavar="PATH",
        help="Path to benchmark_raw.csv (repeat at least twice)",
    )
    out = parser.add_mutually_exclusive_group(required=True)
    out.add_argument(
        "--output-dir",
        metavar="DIR",
        help="Directory to create; writes benchmark_summary.txt inside",
    )
    out.add_argument(
        "--output",
        metavar="FILE",
        help="Direct path to benchmark_summary.txt",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    raw_paths = [resolve_path(p) for p in args.raw]

    if len(raw_paths) < 2:
        print("Error: provide at least two --raw paths.", file=sys.stderr)
        sys.exit(1)

    for path in raw_paths:
        validate_raw_csv(path)

    results: Dict[str, Dict[str, Dict]] = defaultdict(lambda: defaultdict(dict))
    all_warnings: List[str] = []
    per_file_counts: List[Dict[str, int]] = []

    for path in raw_paths:
        loaded = load_results_from_raw_csv(path)
        counts: Dict[str, int] = {}
        for map_type, scenarios in loaded.items():
            counts[map_type] = len(scenarios)
        per_file_counts.append(counts)
        all_warnings.extend(merge_results(results, loaded))

    all_warnings.extend(scenario_count_mismatch_warnings(results, per_file_counts, raw_paths))
    for w in all_warnings:
        print(f"Warning: {w}")

    algo_names = discover_algorithm_names(results)
    if len(algo_names) < 2:
        print(
            f"Error: need at least two distinct algorithms in merged data; found: {algo_names}",
            file=sys.stderr,
        )
        sys.exit(1)

    if args.output_dir:
        out_dir = resolve_path(args.output_dir)
        os.makedirs(out_dir, exist_ok=True)
        summary_path = os.path.join(out_dir, "benchmark_summary.txt")
    else:
        summary_path = resolve_path(args.output)
        os.makedirs(os.path.dirname(summary_path) or ".", exist_ok=True)

    write_benchmark_summary(results, algo_names, summary_path)
    print(f"Algorithms: {', '.join(algo_names)}")
    print(f"Summary written to: {os.path.relpath(summary_path, PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
