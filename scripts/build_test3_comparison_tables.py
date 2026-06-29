"""
Build test_3 on-record comparison tables in all_runs_wide_new.csv format.

Run from repository root:
    python scripts/build_test3_comparison_tables.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.benchmark_comparison_table import (
    aggregate_by_map_type,
    build_stacked_wide_table,
    derive_display_name,
    filter_successful,
    load_all,
    write_stacked_wide_table,
)

TEST3_ROOT = REPO_ROOT / "tests" / "on_record" / "test_3"
DIFF_COLUMN = "none_LE_minus_LE"

NONE_LE_RUNS: Sequence[Tuple[str, str]] = (
    ("OG_alt", "tests/on_record/test_3/none_LE/OG_alt/benchmark_raw.csv"),
    ("MG_alt", "tests/on_record/test_3/none_LE/MG_alt/benchmark_raw.csv"),
    ("CT_alt_cheack", "tests/on_record/test_3/none_LE/CT_alt_cheack/benchmark_raw.csv"),
    ("MxbaeDIG_test_1", "tests/on_record/test_3/none_LE/MxbaeDIG_test_1/benchmark_raw.csv"),
)

LE_RUNS: Sequence[Tuple[str, str]] = (
    ("MxbaeStarLE_test_1", "tests/on_record/test_3/LE/MxbaeStarLE_test_1/benchmark_raw.csv"),
    ("MxbaeMGLE_test_1", "tests/on_record/test_3/LE/MxbaeMGLE_test_1/benchmark_raw.csv"),
    (
        "MxbaeStar_CustomTieLE_test_1",
        "tests/on_record/test_3/LE/MxbaeStar_CustomTieLE_test_1/benchmark_raw.csv",
    ),
    ("MxbaeDIGLE_test_1", "tests/on_record/test_3/LE/MxbaeDIGLE_test_1/benchmark_raw.csv"),
)

PAIRS: Sequence[Tuple[str, str]] = (
    ("MxbaeStar_alt", "MxbaeStar_LE"),
    ("MxbaeMG_alt", "MxbaeMG_LE"),
    ("MxbaeStar_CustomTie_alt", "MxbaeStar_CustomTie_LE"),
    ("MxbaeDIG_alt", "MxbaeDIG_LE"),
)


def _load_long_df(runs: Sequence[Tuple[str, str]]):
    files = [REPO_ROOT / rel_path for _, rel_path in runs]
    labels = [label for label, _ in runs]
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing benchmark files: {', '.join(missing)}")

    combined = load_all(files, labels)
    successful = filter_successful(combined)
    if successful.empty:
        raise ValueError("No successful rows found after filtering.")
    return aggregate_by_map_type(successful)


def _display_specs(
    runs: Sequence[Tuple[str, str]],
    long_df,
    variant: str,
) -> List[Tuple[str, str]]:
    specs: List[Tuple[str, str]] = []
    for run_label, _ in runs:
        algo = long_df.loc[long_df["Run_Label"] == run_label, "algorithm"].iloc[0]
        specs.append((run_label, derive_display_name(algo, variant)))
    return specs


def main() -> None:
    none_le_long = _load_long_df(NONE_LE_RUNS)
    le_long = _load_long_df(LE_RUNS)

    none_le_specs = _display_specs(NONE_LE_RUNS, none_le_long, "alt")
    le_specs = _display_specs(LE_RUNS, le_long, "LE")

    none_le_table = build_stacked_wide_table(none_le_long, none_le_specs)
    le_table = build_stacked_wide_table(le_long, le_specs)

    combined_long = aggregate_by_map_type(
        filter_successful(
            load_all(
                [REPO_ROOT / rel for _, rel in NONE_LE_RUNS + LE_RUNS],
                [label for label, _ in NONE_LE_RUNS + LE_RUNS],
            )
        )
    )
    combined_specs: List[Tuple[str, str]] = []
    for alt_spec, le_spec in zip(none_le_specs, le_specs):
        combined_specs.extend([alt_spec, le_spec])

    combined_table = build_stacked_wide_table(
        combined_long,
        combined_specs,
        pairs=PAIRS,
        diff_column=DIFF_COLUMN,
    )

    write_stacked_wide_table(
        none_le_table,
        TEST3_ROOT / "none_LE" / "comparison_table.csv",
    )
    write_stacked_wide_table(
        le_table,
        TEST3_ROOT / "LE" / "comparison_table.csv",
    )
    write_stacked_wide_table(
        combined_table,
        TEST3_ROOT / "comparison_tables" / "all_runs_wide_new.csv",
    )


if __name__ == "__main__":
    main()
