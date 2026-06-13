"""
Compare multiple benchmark_raw.csv files run on the same scenario list.

Each input file is tagged with a unique Run_Label so that identically named
algorithms coming from different files are never mixed. The tool filters to
successful runs, groups by (Run_Label, algorithm), and reports the mean of the
sensing / generated / expanded metrics.

Run from repository root:
    python scripts/benchmark_comparison_table.py \
        --files tests/benchmark_runs/OG_alt/benchmark_raw.csv \
                tests/benchmark_runs/OG_min_f/benchmark_raw.csv \
        --labels Baseline Modified_LL \
        --output tests/benchmark_runs/comparison_table.csv
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Canonical metric name -> accepted aliases (matched case-insensitively).
METRIC_ALIASES: Dict[str, List[str]] = {
    "sensing": ["sensing", "sensing_ops"],
    "generated": ["generated", "gen", "generated_nodes"],
    "expanded": ["expanded", "expand", "expanded_nodes"],
}
METRICS: List[str] = list(METRIC_ALIASES)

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
        "All files are assumed to come from the same scenario list.\n\n"
        "Example:\n"
        "  python scripts/benchmark_comparison_table.py \\\n"
        "    --files tests/benchmark_runs/OG_alt/benchmark_raw.csv \\\n"
        "            tests/benchmark_runs/OG_min_f/benchmark_raw.csv \\\n"
        "    --labels Baseline Modified_LL \\\n"
        "    --output tests/benchmark_runs/comparison_table.csv"
    )
    parser = argparse.ArgumentParser(
        description="Compare benchmark_raw.csv files by (Run_Label, algorithm) mean metrics.",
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


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    # Ensure all metric columns exist (missing ones become NaN) and are numeric.
    for metric in METRICS:
        if metric not in df.columns:
            df[metric] = pd.NA
        df[metric] = pd.to_numeric(df[metric], errors="coerce")

    grouped = df.groupby(["Run_Label", "algorithm"], dropna=False)
    means = grouped[METRICS].mean()
    counts = grouped.size().rename("n_success")

    table = means.join(counts).reset_index()
    table[METRICS] = table[METRICS].round(2)
    table = table.rename(columns={"algorithm": "Algorithm"})

    ordered_cols = ["Algorithm", "Run_Label", *METRICS, "n_success"]
    table = table[ordered_cols]
    table = table.sort_values(["Algorithm", "Run_Label"]).reset_index(drop=True)
    return table


def write_output(table: pd.DataFrame, output: Optional[str]) -> None:
    if output:
        out_path = resolve_path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(out_path, index=False)
        print(f"Comparison table written to: {os.path.relpath(out_path, PROJECT_ROOT)}")
        print(f"Rows: {len(table)} (one per Run_Label + Algorithm combination)")
    else:
        # Console table rendering is intentionally minimal (no tabulate dependency).
        print(table.to_string(index=False))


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
    successful = filter_successful(combined)

    if successful.empty:
        print("Error: no successful rows found after filtering; nothing to aggregate.", file=sys.stderr)
        sys.exit(1)

    table = aggregate(successful)
    write_output(table, args.output)


if __name__ == "__main__":
    main()
