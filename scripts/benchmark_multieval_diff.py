"""
Per-scenario diff between non-MultiEval and MultiEval benchmark runs.

For each matched scenario (map_type, instance, map, start, goal), computes:
    diff = base_value - multieval_value

Positive diff means MultiEval used fewer nodes/sensing (improvement).

Run from repository root:
    python scripts/benchmark_multieval_diff.py \
        --base tests/on_record/final_project_scenerios/none_LE/MxbaeDIG/benchmark_raw.csv \
        --multieval tests/on_record/final_project_scenerios/none_LE/DIG_MultiEval/benchmark_raw.csv \
        --pair-label MxbaeDIG_vs_DIG_MultiEval \
        --output-detail tests/on_record/final_project_scenerios/none_LE/multieval_diff_detail.csv \
        --output-summary tests/on_record/final_project_scenerios/none_LE/multieval_diff_summary.csv

Batch mode for all final-project pairs:
    python scripts/benchmark_multieval_diff.py --final-project
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.benchmark_comparison_table import (  # noqa: E402
    METRIC_ORDER,
    METRICS,
    SUCCESS_VALUE,
    find_column,
    resolve_path,
    warn,
)

SCENARIO_KEY: List[str] = ["map_type", "instance", "map", "start", "goal"]
FINAL_PROJECT_ROOT = REPO_ROOT / "tests" / "on_record" / "final_project_scenerios"

FINAL_PROJECT_PAIRS: Dict[str, Sequence[Tuple[str, str]]] = {
    "none_LE": (
        ("MxbaeDIG", "DIG_MultiEval"),
        ("MxbaeMG", "MG_MultiEval"),
        ("MxbaeStar", "MxbaeStar_MultiEval"),
        ("MxbaeStar_TD", "TD_MultiEval"),
    ),
    "LE": (
        ("MxbaeDIGLE", "DIG_MultiEvalLE"),
        ("MxbaeMGLE", "MG_MultiEvalLE"),
        ("MxbaeStarLE", "MxbaeStar_MultiEvalLE"),
        ("MxbaeStar_TDLE", "TD_MultiEvalLE"),
    ),
}

DETAIL_COLUMNS: List[str] = [
    "pair",
    "map_type",
    "instance",
    "map",
    "start",
    "goal",
    "metric",
    "base",
    "multieval",
    "diff",
    "pct_diff",
]

SUMMARY_COLUMNS: List[str] = [
    "pair",
    "map_type",
    "metric",
    "n_scenarios",
    "avg_base",
    "avg_multieval",
    "avg_diff",
    "avg_pct_diff",
]


def load_scenario_frame(path: Path) -> pd.DataFrame:
    """Read and normalize a benchmark_raw.csv for scenario-level comparison."""
    df = pd.read_csv(path)
    rel = os.path.relpath(path, REPO_ROOT)
    rename: Dict[str, str] = {}

    map_type_col = find_column(df, ["map_type", "maptype", "map type"])
    if map_type_col is None:
        raise ValueError(f"{rel}: missing required column 'map_type'.")
    if map_type_col != "map_type":
        rename[map_type_col] = "map_type"

    status_col = find_column(df, ["status"])
    if status_col is None:
        warn(f"{rel}: no 'status' column; cannot filter for SUCCESS.")
    elif status_col != "status":
        rename[status_col] = "status"

    for key in ("instance", "map", "start", "goal"):
        if key not in df.columns:
            raise ValueError(f"{rel}: missing required scenario key column '{key}'.")

    for metric in METRICS:
        found = find_column(
            df,
            {
                "sensing": ["sensing", "sensing_ops"],
                "generated": ["generated", "gen", "generated_nodes"],
                "expanded": ["expanded", "expand", "expanded_nodes"],
            }[metric],
        )
        if found is None:
            raise ValueError(f"{rel}: missing required metric column '{metric}'.")
        if found != metric:
            rename[found] = metric

    if rename:
        df = df.rename(columns=rename)

    df["map_type"] = df["map_type"].astype(str).str.strip().str.lower()
    for metric in METRICS:
        df[metric] = pd.to_numeric(df[metric], errors="coerce")

    keep = [*SCENARIO_KEY, "status", *METRICS]
    return df[keep].copy()


def _is_success(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.upper() == SUCCESS_VALUE


def compute_pair_diff(
    base_path: Path,
    multieval_path: Path,
    pair_label: str,
) -> pd.DataFrame:
    """Match scenarios and compute per-scenario metric diffs (base - multieval)."""
    base_df = load_scenario_frame(base_path)
    me_df = load_scenario_frame(multieval_path)

    base_success = base_df[_is_success(base_df["status"])]
    me_success = me_df[_is_success(me_df["status"])]

    base_keys = set(map(tuple, base_success[SCENARIO_KEY].values))
    me_keys = set(map(tuple, me_success[SCENARIO_KEY].values))
    only_base = base_keys - me_keys
    only_me = me_keys - base_keys
    if only_base:
        warn(f"{pair_label}: {len(only_base)} scenarios only in base (SUCCESS).")
    if only_me:
        warn(f"{pair_label}: {len(only_me)} scenarios only in multieval (SUCCESS).")

    merged = base_success.merge(
        me_success,
        on=SCENARIO_KEY,
        how="inner",
        suffixes=("_base", "_me"),
    )
    if merged.empty:
        raise ValueError(f"{pair_label}: no matched SUCCESS scenarios.")

    rows: List[Dict[str, object]] = []
    for _, row in merged.iterrows():
        for metric in METRIC_ORDER:
            base_val = float(row[f"{metric}_base"])
            me_val = float(row[f"{metric}_me"])
            diff = base_val - me_val
            pct_diff = (diff / base_val * 100.0) if base_val != 0 else float("nan")
            rows.append(
                {
                    "pair": pair_label,
                    "map_type": row["map_type"],
                    "instance": row["instance"],
                    "map": row["map"],
                    "start": row["start"],
                    "goal": row["goal"],
                    "metric": metric,
                    "base": round(base_val, 2),
                    "multieval": round(me_val, 2),
                    "diff": round(diff, 2),
                    "pct_diff": round(pct_diff, 2) if pd.notna(pct_diff) else "",
                }
            )

    return pd.DataFrame(rows, columns=DETAIL_COLUMNS)


def summarize_diffs(detail_df: pd.DataFrame) -> pd.DataFrame:
    """Build overall and per-map_type average diff summaries."""
    if detail_df.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    work = detail_df.copy()
    work["pct_diff"] = pd.to_numeric(work["pct_diff"], errors="coerce")

    def _agg(group: pd.DataFrame) -> Dict[str, object]:
        return {
            "n_scenarios": group[["map_type", "instance", "map", "start", "goal"]]
            .drop_duplicates()
            .shape[0],
            "avg_base": round(group["base"].mean(), 2),
            "avg_multieval": round(group["multieval"].mean(), 2),
            "avg_diff": round(group["diff"].mean(), 2),
            "avg_pct_diff": round(group["pct_diff"].mean(), 2),
        }

    overall_rows: List[Dict[str, object]] = []
    for (pair, metric), group in work.groupby(["pair", "metric"], sort=True):
        row = {"pair": pair, "map_type": "all", "metric": metric}
        row.update(_agg(group))
        overall_rows.append(row)

    map_rows: List[Dict[str, object]] = []
    for (pair, metric, map_type), group in work.groupby(
        ["pair", "metric", "map_type"], sort=True
    ):
        row = {"pair": pair, "map_type": map_type, "metric": metric}
        row.update(_agg(group))
        map_rows.append(row)

    summary = pd.DataFrame(overall_rows + map_rows, columns=SUMMARY_COLUMNS)
    summary = summary.sort_values(
        by=["pair", "metric", "map_type"],
        key=lambda col: col.map(lambda v: (0, v) if v == "all" else (1, v))
        if col.name == "map_type"
        else col,
    ).reset_index(drop=True)
    return summary


def print_console_summary(summary_df: pd.DataFrame) -> None:
    """Print a short per-pair report from overall (map_type=all) rows."""
    overall = summary_df[summary_df["map_type"] == "all"]
    if overall.empty:
        print("No summary data to report.")
        return

    for pair in overall["pair"].unique():
        pair_rows = overall[overall["pair"] == pair]
        n = int(pair_rows["n_scenarios"].iloc[0])
        print(f"\n{pair} ({n} scenarios)")
        for _, row in pair_rows.iterrows():
            verdict = "MultiEval better" if row["avg_diff"] > 0 else (
                "MultiEval worse" if row["avg_diff"] < 0 else "tie"
            )
            print(
                f"  {row['metric']:<9} avg_diff = {row['avg_diff']:+7.1f}  "
                f"avg_pct = {row['avg_pct_diff']:+6.1f}%  ({verdict})"
            )


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    rel = os.path.relpath(path, REPO_ROOT)
    print(f"Written: {rel} ({len(df)} rows)")


def run_pair(
    base_path: Path,
    multieval_path: Path,
    pair_label: str,
    output_detail: Optional[Path],
    output_summary: Optional[Path],
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    detail = compute_pair_diff(base_path, multieval_path, pair_label)
    summary = summarize_diffs(detail)
    if output_detail:
        write_csv(detail, output_detail)
    if output_summary:
        write_csv(summary, output_summary)
    return detail, summary


def run_final_project() -> None:
    """Run all predefined final-project pairs and write combined CSVs per category."""
    for category, pairs in FINAL_PROJECT_PAIRS.items():
        category_root = FINAL_PROJECT_ROOT / category
        all_detail: List[pd.DataFrame] = []
        all_summary: List[pd.DataFrame] = []

        print(f"\n{'=' * 60}")
        print(f"Category: {category}")
        print(f"{'=' * 60}")

        for base_name, me_name in pairs:
            base_path = category_root / base_name / "benchmark_raw.csv"
            me_path = category_root / me_name / "benchmark_raw.csv"
            pair_label = f"{base_name}_vs_{me_name}"

            if not base_path.is_file():
                raise FileNotFoundError(f"Missing base file: {base_path}")
            if not me_path.is_file():
                raise FileNotFoundError(f"Missing multieval file: {me_path}")

            detail, summary = run_pair(base_path, me_path, pair_label, None, None)
            all_detail.append(detail)
            all_summary.append(summary)

        combined_detail = pd.concat(all_detail, ignore_index=True)
        combined_summary = pd.concat(all_summary, ignore_index=True)

        detail_path = category_root / "multieval_diff_detail.csv"
        summary_path = category_root / "multieval_diff_summary.csv"
        write_csv(combined_detail, detail_path)
        write_csv(combined_summary, summary_path)
        print_console_summary(combined_summary)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Per-scenario diff between non-MultiEval and MultiEval benchmark runs."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python scripts/benchmark_multieval_diff.py --final-project\n\n"
            "  python scripts/benchmark_multieval_diff.py \\\n"
            "    --base tests/on_record/final_project_scenerios/none_LE/MxbaeDIG/benchmark_raw.csv \\\n"
            "    --multieval tests/on_record/final_project_scenerios/none_LE/DIG_MultiEval/benchmark_raw.csv \\\n"
            "    --pair-label MxbaeDIG_vs_DIG_MultiEval \\\n"
            "    --output-detail out/detail.csv \\\n"
            "    --output-summary out/summary.csv"
        ),
    )
    parser.add_argument(
        "--final-project",
        action="store_true",
        help="Run all predefined final-project pairs (none_LE + LE).",
    )
    parser.add_argument("--base", metavar="PATH", help="Path to non-MultiEval benchmark_raw.csv.")
    parser.add_argument(
        "--multieval",
        metavar="PATH",
        help="Path to MultiEval benchmark_raw.csv.",
    )
    parser.add_argument(
        "--pair-label",
        metavar="LABEL",
        help="Label for this base vs multieval pair (used in output).",
    )
    parser.add_argument(
        "--output-detail",
        metavar="FILE",
        help="Path to write per-scenario detail CSV.",
    )
    parser.add_argument(
        "--output-summary",
        metavar="FILE",
        help="Path to write averaged summary CSV.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    if args.final_project:
        run_final_project()
        return

    missing = [
        name
        for name, value in (
            ("--base", args.base),
            ("--multieval", args.multieval),
            ("--pair-label", args.pair_label),
        )
        if not value
    ]
    if missing:
        print(
            f"Error: single-pair mode requires {', '.join(missing)} "
            "(or use --final-project).",
            file=sys.stderr,
        )
        sys.exit(1)

    detail, summary = run_pair(
        resolve_path(args.base),
        resolve_path(args.multieval),
        args.pair_label,
        resolve_path(args.output_detail) if args.output_detail else None,
        resolve_path(args.output_summary) if args.output_summary else None,
    )
    print_console_summary(summary)
    if not args.output_detail and not args.output_summary:
        print("\n(detail: {} scenario-rows)".format(len(detail)))


if __name__ == "__main__":
    main()
