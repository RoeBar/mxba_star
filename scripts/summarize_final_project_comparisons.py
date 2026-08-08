"""
Consolidate final-project on-record CSVs into four comparison summaries
(±LE × ±MultiEval). Algorithms are ordered Mxa → primary Mxbae → others.

Run from repository root:
    python scripts/summarize_final_project_comparisons.py
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.benchmark_resumable import (
    load_results_from_raw_csv,
    merge_results,
    write_benchmark_summary,
)
from scripts.benchmark_comparison_table import (
    aggregate_by_map_type,
    build_stacked_wide_table,
    filter_successful,
    load_all,
    write_stacked_wide_table,
)

FINAL_ROOT = REPO_ROOT / "tests" / "on_record" / "final_project_scenerios"
TABLES_DIR = FINAL_ROOT / "tables"

# Folder name under none_LE/ or LE/ → output algorithm row order.
ComparisonGroup = Tuple[str, str, str, str, List[str]]
# (label, category_folder, txt_filename, csv_table_filename, algorithm names)

GROUPS: List[ComparisonGroup] = [
    (
        "none_LE / classic",
        "none_LE",
        "comparison_none_LE_classic.txt",
        "comparison_table_non_MultiEval_none_LE.csv",
        ["MxaStar", "MxbaeStar", "MxbaeMG", "MxbaeDIG", "MxbaeStar_TD"],
    ),
    (
        "none_LE / MultiEval",
        "none_LE",
        "comparison_none_LE_MultiEval.txt",
        "comparison_table_MultiEval_none_LE.csv",
        [
            "MxaStar",
            "MxbaeStar_MultiEval",
            "MG_MultiEval",
            "DIG_MultiEval",
            "TD_MultiEval",
        ],
    ),
    (
        "LE / classic",
        "LE",
        "comparison_LE_classic.txt",
        "comparison_table_non_MultiEval_LE.csv",
        ["MxaStarLE", "MxbaeStarLE", "MxbaeMGLE", "MxbaeDIGLE", "MxbaeStar_TDLE"],
    ),
    (
        "LE / MultiEval",
        "LE",
        "comparison_LE_MultiEval.txt",
        "comparison_table_MultiEval_LE.csv",
        [
            "MxaStarLE",
            "MxbaeStar_MultiEvalLE",
            "MG_MultiEvalLE",
            "DIG_MultiEvalLE",
            "TD_MultiEvalLE",
        ],
    ),
]

METRICS = ("sensing", "generated", "expanded")
ResultsDict = Dict[str, Dict[str, Dict[str, Any]]]


def load_group_results(category: str, algo_names: List[str]) -> ResultsDict:
    """Merge per-algorithm benchmark_raw.csv files into the nested results dict."""
    merged: ResultsDict = defaultdict(lambda: defaultdict(dict))
    for name in algo_names:
        csv_path = FINAL_ROOT / category / name / "benchmark_raw.csv"
        if not csv_path.is_file():
            raise FileNotFoundError(f"Missing results CSV: {csv_path}")
        loaded = load_results_from_raw_csv(str(csv_path))
        warnings = merge_results(merged, loaded)
        for w in warnings:
            print(f"  warning: {w}")
    return merged


def aggregate_rows(
    results: ResultsDict,
    algo_names: List[str],
) -> List[Dict[str, Any]]:
    """One overview row per algorithm: means over SUCCESS runs + status counts."""
    rows: List[Dict[str, Any]] = []
    for name in algo_names:
        succeeded = timeouts = subopts = errors = 0
        metric_sums = {m: 0.0 for m in METRICS}
        success_count = 0
        for scenarios in results.values():
            for scen_data in scenarios.values():
                data = scen_data.get(name)
                if not data:
                    continue
                status = data.get("status")
                if status == "SUCCESS":
                    succeeded += 1
                    success_count += 1
                    for m in METRICS:
                        metric_sums[m] += float(data.get(m, 0) or 0)
                elif status == "TIMEOUT":
                    timeouts += 1
                elif status == "SUBOPTIMAL_ERROR":
                    subopts += 1
                elif status == "ERROR":
                    errors += 1

        means = {
            m: (metric_sums[m] / success_count if success_count else 0.0)
            for m in METRICS
        }
        rows.append(
            {
                "algorithm": name,
                "sensing_mean": means["sensing"],
                "generated_mean": means["generated"],
                "expanded_mean": means["expanded"],
                "succeeded": succeeded,
                "timeouts": timeouts,
                "suboptimal": subopts,
                "errors": errors,
            }
        )
    return rows


def format_aggregate_overview(
    label: str,
    category: str,
    algo_names: List[str],
    rows: List[Dict[str, Any]],
) -> str:
    lines: List[str] = []
    lines.append(f"FINAL PROJECT COMPARISON: {label}")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Category folder: {category}")
    lines.append(f"Algorithms (row order): {', '.join(algo_names)}")
    lines.append("")
    lines.append("Aggregate overview (SUCCESS runs only for means; lower is better):")
    lines.append("-" * 100)
    lines.append(
        f"{'Algorithm':<28} | {'Sensing':>10} | {'Generated':>10} | {'Expanded':>10} | "
        f"{'OK':>4} | {'TO':>3} | {'Sub':>3} | {'Err':>3}"
    )
    lines.append("-" * 100)
    for row in rows:
        lines.append(
            f"{row['algorithm']:<28} | "
            f"{row['sensing_mean']:>10.2f} | "
            f"{row['generated_mean']:>10.2f} | "
            f"{row['expanded_mean']:>10.2f} | "
            f"{row['succeeded']:>4} | "
            f"{row['timeouts']:>3} | "
            f"{row['suboptimal']:>3} | "
            f"{row['errors']:>3}"
        )
    lines.append("-" * 100)
    lines.append("")
    lines.append("Pairwise head-to-head by map type follows.")
    lines.append("")
    return "\n".join(lines)


def write_group_summary(
    label: str,
    category: str,
    output_name: str,
    algo_names: List[str],
) -> Path:
    print(f"Building {label} ...")
    results = load_group_results(category, algo_names)
    rows = aggregate_rows(results, algo_names)
    overview = format_aggregate_overview(label, category, algo_names, rows)

    out_path = FINAL_ROOT / output_name
    write_benchmark_summary(results, algo_names, str(out_path))
    pairwise = out_path.read_text(encoding="utf-8")
    out_path.write_text(overview + pairwise, encoding="utf-8")
    print(f"  Wrote {out_path.relative_to(REPO_ROOT).as_posix()}")
    return out_path


def write_group_table(
    label: str,
    category: str,
    table_name: str,
    algo_names: List[str],
) -> Path:
    """Wide book-format CSV: Algorithm | Metric | city,dao,maze,random,room,warframe."""
    files = [FINAL_ROOT / category / name / "benchmark_raw.csv" for name in algo_names]
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing results CSV(s): {', '.join(missing)}")

    combined = load_all(files, algo_names)
    successful = filter_successful(combined)
    if successful.empty:
        raise ValueError(f"{label}: no SUCCESS rows to aggregate.")

    long_df = aggregate_by_map_type(successful)
    # Run_Label == algorithm folder name; preserve Mxa → Mxbae → others order.
    run_specs = [(name, name) for name in algo_names]
    table = build_stacked_wide_table(long_df, run_specs)
    out_path = TABLES_DIR / table_name
    write_stacked_wide_table(table, out_path)
    return out_path


def main() -> int:
    if not FINAL_ROOT.is_dir():
        print(f"error: missing directory {FINAL_ROOT}", file=sys.stderr)
        return 1

    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    for label, category, output_name, table_name, algo_names in GROUPS:
        try:
            write_group_summary(label, category, output_name, algo_names)
            write_group_table(label, category, table_name, algo_names)
        except (FileNotFoundError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
