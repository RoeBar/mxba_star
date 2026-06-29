"""
Compare multiple benchmark_raw.csv files run on the same scenario list.

Each input file is tagged with a unique Run_Label so that identically named
algorithms coming from different files are never mixed. The tool filters to
successful runs, groups by (Run_Label, algorithm, map_type), and writes a wide
pivot table per Run_Label: algorithms in column 1, metrics as sub-rows in
column 2, map types as data columns.

Run from repository root:
    python scripts/benchmark_comparison_table.py \
        --files tests/benchmark_runs/test_LE/benchmark_raw.csv \
        --output tests/benchmark_runs/test_LE/comparison_table.csv

Multi-run (one CSV per label):
    python scripts/benchmark_comparison_table.py \
        --files tests/benchmark_runs/OG_alt/benchmark_raw.csv \
                tests/benchmark_runs/OG_min_f/benchmark_raw.csv \
        --labels OG_alt OG_min_f \
        --output tests/benchmark_runs/comparison_table.csv
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Canonical metric name -> accepted aliases (matched case-insensitively).
METRIC_ALIASES: Dict[str, List[str]] = {
    "sensing": ["sensing", "sensing_ops"],
    "generated": ["generated", "gen", "generated_nodes"],
    "expanded": ["expanded", "expand", "expanded_nodes"],
}
METRICS: List[str] = list(METRIC_ALIASES)
METRIC_ORDER: List[str] = ["sensing", "expanded", "generated"]

MAP_TYPE_ALIASES: List[str] = ["map_type", "maptype", "map type"]
MAP_TYPE_ORDER: List[str] = ["city", "dao", "maze", "random", "room", "warframe"]

ALGORITHM_ALIASES: List[str] = ["algorithm"]
STATUS_ALIASES: List[str] = ["status"]
SUCCESS_VALUE = "SUCCESS"


def resolve_path(path: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def warn(message: str) -> None:
    print(f"Warning: {message}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "All files are assumed to come from the same scenario list.\n"
        "Output is a wide table per Run_Label: Algorithm | Metric | map types.\n\n"
        "Example (single run):\n"
        "  python scripts/benchmark_comparison_table.py \\\n"
        "    --files tests/benchmark_runs/test_LE/benchmark_raw.csv \\\n"
        "    --output tests/benchmark_runs/test_LE/comparison_table.csv\n\n"
        "Example (multi-run — writes comparison_table_<label>.csv per file):\n"
        "  python scripts/benchmark_comparison_table.py \\\n"
        "    --files tests/benchmark_runs/OG_alt/benchmark_raw.csv \\\n"
        "            tests/benchmark_runs/OG_min_f/benchmark_raw.csv \\\n"
        "    --labels OG_alt OG_min_f \\\n"
        "    --output tests/benchmark_runs/comparison_table.csv"
    )
    parser = argparse.ArgumentParser(
        description=(
            "Compare benchmark_raw.csv files; wide pivot table per Run_Label "
            "with map-type columns."
        ),
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--files",
        nargs="+",
        required=True,
        metavar="PATH",
        help="Paths to benchmark_raw.csv files (one or more).",
    )
    parser.add_argument(
        "--labels",
        nargs="+",
        metavar="LABEL",
        help=(
            "Labels for each file (must match the number of --files). "
            "If omitted, the parent folder name (or filename stem) is used."
        ),
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="Optional path to save the comparison table as CSV.",
    )
    parser.add_argument(
        "--exclude-algorithms",
        nargs="+",
        metavar="NAME",
        help="Drop rows whose algorithm name matches exactly (after SUCCESS filter).",
    )
    parser.add_argument(
        "--combine",
        action="store_true",
        help="Merge multiple input files into one wide table (single output).",
    )
    return parser


def default_label(path: Path) -> str:
    parent = path.parent.name
    if parent and parent != ".":
        return parent
    return path.stem


def resolve_labels(files: List[Path], labels: Optional[List[str]]) -> List[str]:
    if labels is None:
        return [default_label(p) for p in files]
    if len(labels) != len(files):
        raise ValueError(
            f"--labels count ({len(labels)}) must match --files count ({len(files)})."
        )
    return labels


def find_column(df: pd.DataFrame, aliases: List[str]) -> Optional[str]:
    lookup = {str(col).strip().lower(): col for col in df.columns}
    for alias in aliases:
        if alias in lookup:
            return lookup[alias]
    return None


def load_labeled_frame(path: Path, label: str) -> pd.DataFrame:
    """Read one CSV, normalize column names, and inject the Run_Label column."""
    df = pd.read_csv(path)
    rel = os.path.relpath(path, PROJECT_ROOT)

    rename: Dict[str, str] = {}

    algo_col = find_column(df, ALGORITHM_ALIASES)
    if algo_col is None:
        warn(f"{rel}: no 'algorithm' column found; rows will use '<unknown>'.")
        df["algorithm"] = "<unknown>"
    elif algo_col != "algorithm":
        rename[algo_col] = "algorithm"

    map_type_col = find_column(df, MAP_TYPE_ALIASES)
    if map_type_col is None:
        warn(f"{rel}: no 'map_type' column found; rows will use '<unknown>'.")
        df["map_type"] = "<unknown>"
    elif map_type_col != "map_type":
        rename[map_type_col] = "map_type"

    status_col = find_column(df, STATUS_ALIASES)
    if status_col is None:
        warn(f"{rel}: no 'status' column found; cannot filter for SUCCESS, keeping all rows.")
    elif status_col != "status":
        rename[status_col] = "status"

    for canonical, aliases in METRIC_ALIASES.items():
        found = find_column(df, aliases)
        if found is None:
            warn(f"{rel}: missing metric column '{canonical}'; it will be NaN for this file.")
        elif found != canonical:
            rename[found] = canonical

    if rename:
        df = df.rename(columns=rename)

    df["map_type"] = df["map_type"].astype(str).str.strip().str.lower()
    df["Run_Label"] = label
    return df


def load_all(files: List[Path], labels: List[str]) -> pd.DataFrame:
    frames: List[pd.DataFrame] = []
    for path, label in zip(files, labels):
        frames.append(load_labeled_frame(path, label))
    return pd.concat(frames, ignore_index=True, sort=False)


def filter_successful(df: pd.DataFrame) -> pd.DataFrame:
    if "status" not in df.columns:
        warn("No 'status' column in combined data; skipping SUCCESS filter.")
        return df
    mask = df["status"].astype(str).str.strip().str.upper() == SUCCESS_VALUE
    return df[mask]


def exclude_algorithms(df: pd.DataFrame, names: Optional[List[str]]) -> pd.DataFrame:
    if not names:
        return df
    excluded = set(names)
    before = len(df)
    filtered = df[~df["algorithm"].isin(excluded)]
    dropped = before - len(filtered)
    if dropped:
        print(f"Excluded {dropped} rows for algorithms: {', '.join(sorted(excluded))}")
    return filtered


def aggregate_by_map_type(df: pd.DataFrame) -> pd.DataFrame:
    """Long table: mean metrics per (Run_Label, algorithm, map_type)."""
    df = df.copy()
    for metric in METRICS:
        if metric not in df.columns:
            df[metric] = pd.NA
        df[metric] = pd.to_numeric(df[metric], errors="coerce")

    grouped = df.groupby(["Run_Label", "algorithm", "map_type"], dropna=False)
    means = grouped[METRICS].mean().round(2)
    return means.reset_index()


def map_type_columns(long_df: pd.DataFrame) -> List[str]:
    """Stable map-type column order: known types first, then any extras from data."""
    present = set(long_df["map_type"].dropna().unique())
    ordered = [mt for mt in MAP_TYPE_ORDER if mt in present]
    extras = sorted(present - set(MAP_TYPE_ORDER))
    return ordered + extras


def derive_display_name(algorithm: str, variant: str) -> str:
    """Build suffixed algorithm label for stacked-wide tables."""
    if variant == "alt":
        return f"{algorithm}_alt"
    if variant == "LE":
        base = algorithm[:-2] if algorithm.endswith("LE") else algorithm
        return f"{base}_LE"
    raise ValueError(f"Unknown variant {variant!r}; expected 'alt' or 'LE'.")


def grand_mean_for_row(row: Dict[str, object], map_types: Sequence[str]) -> float:
    """Mean of map-type metric values in one wide-table row."""
    values: List[float] = []
    for mt in map_types:
        value = row.get(mt)
        if value in ("", None) or (isinstance(value, float) and pd.isna(value)):
            continue
        values.append(float(value))
    if not values:
        return float("nan")
    return round(sum(values) / len(values), 2)


def _build_display_block(
    long_df: pd.DataFrame,
    run_label: str,
    display_name: str,
    map_types: List[str],
) -> List[Dict[str, object]]:
    """Build three wide rows for one run/display name."""
    subset = long_df[long_df["Run_Label"] == run_label]
    if subset.empty:
        raise ValueError(f"No aggregated data for Run_Label={run_label!r}.")

    algo = subset["algorithm"].iloc[0]
    algo_data = subset[subset["algorithm"] == algo]
    rows: List[Dict[str, object]] = []
    for i, metric in enumerate(METRIC_ORDER):
        row: Dict[str, object] = {
            "Algorithm": display_name if i == 0 else "",
            "Metric": metric,
        }
        for mt in map_types:
            mt_rows = algo_data[algo_data["map_type"] == mt]
            if mt_rows.empty or metric not in mt_rows.columns:
                row[mt] = ""
            else:
                value = mt_rows[metric].iloc[0]
                row[mt] = "" if pd.isna(value) else value
        rows.append(row)
    return rows


def build_stacked_wide_table(
    long_df: pd.DataFrame,
    run_specs: Sequence[Tuple[str, str]],
    pairs: Optional[Sequence[Tuple[str, str]]] = None,
    diff_column: Optional[str] = None,
) -> pd.DataFrame:
    """
    Build a stacked wide table from ordered (run_label, display_name) specs.

    When pairs and diff_column are set, the first name in each pair receives
    grand_mean(first) - grand_mean(second) on each metric row.
    """
    map_types = map_type_columns(long_df)
    block_cache: Dict[str, List[Dict[str, object]]] = {}
    rows: List[Dict[str, object]] = []

    for run_label, display_name in run_specs:
        block = _build_display_block(long_df, run_label, display_name, map_types)
        block_cache[display_name] = block
        for row in block:
            if diff_column:
                row[diff_column] = ""
            rows.append(row)

    if diff_column and pairs:
        for left, right in pairs:
            for left_row, right_row in zip(block_cache[left], block_cache[right]):
                left_row[diff_column] = round(
                    grand_mean_for_row(left_row, map_types)
                    - grand_mean_for_row(right_row, map_types),
                    2,
                )

    columns: List[str] = ["Algorithm", "Metric", *map_types]
    if diff_column:
        columns.append(diff_column)
    return pd.DataFrame(rows, columns=columns)


def write_stacked_wide_table(
    table: pd.DataFrame,
    output: Path,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(output, index=False)
    rel = os.path.relpath(output, PROJECT_ROOT)
    algo_count = table["Algorithm"].astype(str).str.strip().ne("").sum()
    print(
        f"Comparison table written to: {rel} "
        f"({algo_count} algorithms, {len(table)} rows)"
    )


def pivot_to_wide(long_df: pd.DataFrame, run_label: str) -> pd.DataFrame:
    """Build wide layout for one Run_Label: Algorithm | Metric | map-type columns."""
    subset = long_df[long_df["Run_Label"] == run_label]
    map_types = map_type_columns(subset)

    rows: List[Dict[str, object]] = []
    for algo in sorted(subset["algorithm"].unique()):
        algo_data = subset[subset["algorithm"] == algo]
        for i, metric in enumerate(METRIC_ORDER):
            row: Dict[str, object] = {
                "Algorithm": algo if i == 0 else "",
                "Metric": metric,
            }
            for mt in map_types:
                mt_rows = algo_data[algo_data["map_type"] == mt]
                if mt_rows.empty or metric not in mt_rows.columns:
                    row[mt] = ""
                else:
                    value = mt_rows[metric].iloc[0]
                    row[mt] = "" if pd.isna(value) else value
            rows.append(row)

    columns = ["Algorithm", "Metric", *map_types]
    return pd.DataFrame(rows, columns=columns)


def output_path_for_label(base_output: Path, label: str, multi_run: bool) -> Path:
    if multi_run:
        return base_output.with_name(f"{base_output.stem}_{label}{base_output.suffix}")
    return base_output


def write_outputs(
    long_df: pd.DataFrame,
    labels: List[str],
    output: Optional[str],
    multi_run: bool,
) -> None:
    tables = {label: pivot_to_wide(long_df, label) for label in labels}

    if not output:
        for label, table in tables.items():
            if multi_run:
                print(f"\n=== Run_Label: {label} ===")
            print(table.to_string(index=False))
        return

    base_path = resolve_path(output)
    base_path.parent.mkdir(parents=True, exist_ok=True)

    for label, table in tables.items():
        out_path = output_path_for_label(base_path, label, multi_run)
        table.to_csv(out_path, index=False)
        rel = os.path.relpath(out_path, PROJECT_ROOT)
        algo_count = table["Algorithm"].astype(str).str.strip().ne("").sum()
        print(
            f"Comparison table written to: {rel} "
            f"({algo_count} algorithms, {len(table)} rows)"
        )


def main() -> None:
    args = build_parser().parse_args()

    files = [resolve_path(p) for p in args.files]
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        print("Error: the following files were not found:", file=sys.stderr)
        for m in missing:
            print(f"  {m}", file=sys.stderr)
        sys.exit(1)

    try:
        labels = resolve_labels(files, args.labels)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    combined = load_all(files, labels)
    if args.combine:
        combined["Run_Label"] = "combined"
        labels = ["combined"]

    successful = filter_successful(combined)
    successful = exclude_algorithms(successful, args.exclude_algorithms)

    if successful.empty:
        print("Error: no successful rows found after filtering; nothing to aggregate.", file=sys.stderr)
        sys.exit(1)

    long_df = aggregate_by_map_type(successful)
    multi_run = len(labels) > 1 and not args.combine
    write_outputs(long_df, labels, args.output, multi_run)


if __name__ == "__main__":
    main()
