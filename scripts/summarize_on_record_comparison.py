"""
Consolidate on-record benchmark CSVs into a single head-to-head summary file.

Run from repository root:
    python scripts/summarize_on_record_comparison.py
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

SCENARIO_KEY_FIELDS = ("map_type", "instance", "map", "start", "goal")
METRICS = ("sensing", "generated", "expanded")
ALGO_A = "MxbaeMG"
ALGO_B = "MxaStar"

MXA_VS_MXBAEMG_ROOT = REPO_ROOT / "tests" / "on_record" / "Mxa_vs_MxbaeMG"
OUTPUT_FILE = MXA_VS_MXBAEMG_ROOT / "benchmark_summary_MxaStar_vs_MxbaeMG.txt"


@dataclass
class MapSource:
    map_type: str
    label: str
    paired_csv: Optional[Path] = None
    csv_a: Optional[Path] = None
    csv_b: Optional[Path] = None


MXA_VS_MXBAEMG_SOURCES: List[MapSource] = [
    MapSource(
        map_type="room",
        label="MxaStar_MxbaeMG_room_5m_30s",
        paired_csv=MXA_VS_MXBAEMG_ROOT / "MxaStar_MxbaeMG_room_5m_30s" / "benchmark_raw.csv",
    ),
    MapSource(
        map_type="maze",
        label="MxaStar_MxbaeMG_maze_5m_50s",
        paired_csv=MXA_VS_MXBAEMG_ROOT / "MxaStar_MxbaeMG_maze_5m_50s" / "benchmark_raw.csv",
    ),
    MapSource(
        map_type="dao",
        label="MxaStar_MxbaeMG_dao_min120_max250_5m_50s",
        paired_csv=MXA_VS_MXBAEMG_ROOT
        / "MxaStar_MxbaeMG_dao_min120_max250_5m_50s"
        / "benchmark_raw.csv",
    ),
    MapSource(
        map_type="city",
        label="MxaStar_MxbaeMG_City_min120_max250_5m_30s",
        paired_csv=MXA_VS_MXBAEMG_ROOT
        / "MxaStar_MxbaeMG_City_min120_max250_5m_30s"
        / "benchmark_raw.csv",
    ),
    MapSource(
        map_type="warframe",
        label="WARFRAME (MxaStar + MxbaeMG separate runs)",
        csv_a=MXA_VS_MXBAEMG_ROOT
        / "WARFRAME"
        / "MxbaeMG_WARFRAME_min120_max250_5m_50s"
        / "benchmark_raw.csv",
        csv_b=MXA_VS_MXBAEMG_ROOT
        / "WARFRAME"
        / "MxaStar_WARFRAME_min120_max250_5m_50s"
        / "benchmark_raw.csv",
    ),
]


ScenarioKey = Tuple[str, str, str, str, str]
ScenarioDict = Dict[str, Dict[str, dict]]


def scenario_key(row: dict) -> ScenarioKey:
    return tuple(row[f] for f in SCENARIO_KEY_FIELDS)  # type: ignore[return-value]


def parse_row(row: dict) -> dict:
    return {
        "status": row["status"],
        "sensing": float(row["sensing"]),
        "generated": float(row["generated"]),
        "expanded": float(row["expanded"]),
    }


def load_paired_csv(path: Path) -> ScenarioDict:
    scenarios: ScenarioDict = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = scenario_key(row)
            algo = row["algorithm"]
            if key not in scenarios:
                scenarios[key] = {}
            scenarios[key][algo] = parse_row(row)
    return scenarios


def load_solo_csv(path: Path, algorithm: str) -> ScenarioDict:
    scenarios: ScenarioDict = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = scenario_key(row)
            if key not in scenarios:
                scenarios[key] = {}
            scenarios[key][algorithm] = parse_row(row)
    return scenarios


def merge_solo_csvs(csv_a: Path, csv_b: Path, algo_a: str, algo_b: str) -> ScenarioDict:
    left = load_solo_csv(csv_a, algo_a)
    right = load_solo_csv(csv_b, algo_b)
    merged: ScenarioDict = {}
    all_keys = set(left.keys()) | set(right.keys())
    for key in all_keys:
        merged[key] = {}
        if key in left and algo_a in left[key]:
            merged[key][algo_a] = left[key][algo_a]
        if key in right and algo_b in right[key]:
            merged[key][algo_b] = right[key][algo_b]
    return merged


def load_map_scenarios(source: MapSource) -> ScenarioDict:
    if source.paired_csv is not None:
        return load_paired_csv(source.paired_csv)
    if source.csv_a is not None and source.csv_b is not None:
        return merge_solo_csvs(source.csv_a, source.csv_b, ALGO_A, ALGO_B)
    raise ValueError(f"No CSV paths configured for map source {source.label}")


@dataclass
class ComparisonStats:
    valid_runs: int = 0
    metrics: Dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.metrics:
            self.metrics = {
                m: {
                    "a_wins": 0,
                    "b_wins": 0,
                    "ties": 0,
                    "a_margins": [],
                    "b_margins": [],
                    "a_vals": [],
                    "b_vals": [],
                }
                for m in METRICS
            }


def compare_scenarios(scenarios: ScenarioDict, algo_a: str, algo_b: str) -> ComparisonStats:
    stats = ComparisonStats()
    for scen_data in scenarios.values():
        data_a = scen_data.get(algo_a)
        data_b = scen_data.get(algo_b)
        if not data_a or not data_b:
            continue
        if data_a["status"] != "SUCCESS" or data_b["status"] != "SUCCESS":
            continue
        stats.valid_runs += 1
        for m in METRICS:
            val_a = data_a[m]
            val_b = data_b[m]
            stats.metrics[m]["a_vals"].append(val_a)
            stats.metrics[m]["b_vals"].append(val_b)
            if val_a < val_b:
                stats.metrics[m]["a_wins"] += 1
                if val_b > 0:
                    stats.metrics[m]["a_margins"].append(((val_b - val_a) / val_b) * 100)
            elif val_b < val_a:
                stats.metrics[m]["b_wins"] += 1
                if val_a > 0:
                    stats.metrics[m]["b_margins"].append(((val_a - val_b) / val_a) * 100)
            else:
                stats.metrics[m]["ties"] += 1
    return stats


def status_tally(scenarios: ScenarioDict, algo: str) -> Tuple[int, int, int]:
    succeeded = timeouts = subopts = 0
    for scen in scenarios.values():
        data = scen.get(algo)
        if not data:
            continue
        status = data["status"]
        if status == "SUCCESS":
            succeeded += 1
        elif status == "TIMEOUT":
            timeouts += 1
        elif status == "SUBOPTIMAL_ERROR":
            subopts += 1
    return succeeded, timeouts, subopts


def write_comparison_block(
    f,
    algo_a: str,
    algo_b: str,
    stats: ComparisonStats,
) -> None:
    f.write(f"Pair: {algo_a} (A) vs {algo_b} (B) | Shared Valid Runs: {stats.valid_runs}\n")
    f.write(f"{'-' * 100}\n")
    f.write(
        f"{'Metric':<12} | {'A Wins':<6} | {'B Wins':<6} | {'Ties':<4} | "
        f"{'A Mean':<9} | {'B Mean':<9} | {'A Avg Margin (%)':<16} | {'B Avg Margin (%)':<16}\n"
    )
    f.write(f"{'-' * 100}\n")
    if stats.valid_runs > 0:
        for m in METRICS:
            ms = stats.metrics[m]
            a_wins, b_wins, ties = ms["a_wins"], ms["b_wins"], ms["ties"]
            a_margin_avg = sum(ms["a_margins"]) / len(ms["a_margins"]) if ms["a_margins"] else 0
            b_margin_avg = sum(ms["b_margins"]) / len(ms["b_margins"]) if ms["b_margins"] else 0
            a_margin_str = f"saved {a_margin_avg:>4.1f}%" if a_wins > 0 else "-"
            b_margin_str = f"saved {b_margin_avg:>4.1f}%" if b_wins > 0 else "-"
            av, bv = ms["a_vals"], ms["b_vals"]
            a_mean = sum(av) / len(av) if av else 0.0
            b_mean = sum(bv) / len(bv) if bv else 0.0
            f.write(
                f"{m.capitalize():<12} | {a_wins:<6} | {b_wins:<6} | {ties:<4} | "
                f"{a_mean:>9.2f} | {b_mean:>9.2f} | {a_margin_str:<16} | {b_margin_str:<16}\n"
            )
    else:
        f.write("(No common successful runs to compare)\n")
    f.write("\n")


def write_map_section(
    f,
    map_type: str,
    scenarios: ScenarioDict,
    source_label: str,
) -> ComparisonStats:
    total_scenarios = len(scenarios)
    f.write(f"{'=' * 100}\n")
    f.write(f"Map Type: {map_type.upper()} | Total Scenarios Sampled: {total_scenarios}\n")
    f.write(f"Source: {source_label}\n")
    f.write(f"{'=' * 100}\n")
    stats = compare_scenarios(scenarios, ALGO_A, ALGO_B)
    write_comparison_block(f, ALGO_A, ALGO_B, stats)
    f.write(f"{'-' * 100}\n")
    f.write(
        f"Algorithm Status Tally ({map_type.capitalize()} - {total_scenarios} Total Scenarios Sampled):\n"
    )
    for name in (ALGO_A, ALGO_B):
        succeeded, timeouts, subopts = status_tally(scenarios, name)
        f.write(
            f" * {name:<10}: {succeeded:>3} Succeeded | {timeouts:>2} Timeouts | {subopts:>2} Suboptimal\n"
        )
    f.write(f"{'=' * 100}\n\n")
    return stats


def merge_all_scenarios(map_results: List[Tuple[str, ScenarioDict]]) -> ScenarioDict:
    combined: ScenarioDict = {}
    for map_type, scenarios in map_results:
        for key, scen_data in scenarios.items():
            mt, inst, map_name, start, goal = key
            composite_key: ScenarioKey = (map_type, inst, map_name, start, goal)
            if composite_key not in combined:
                combined[composite_key] = {}
            for algo, data in scen_data.items():
                combined[composite_key][algo] = data
    return combined


def write_header(f, sources: List[MapSource]) -> None:
    f.write("CONSOLIDATED BENCHMARK SUMMARY: MxbaeMG vs MxaStar\n")
    f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.write("\n")
    f.write("Algorithms:\n")
    f.write("  A - MxbaeMG: Bidirectional MXBAE* with Manhattan-gap opposing-frontier heuristic\n")
    f.write("  B - MxaStar: Unidirectional MXA* with Oracle (exact lower-bound heuristic)\n")
    f.write("\n")
    f.write("Primary metrics: sensing (grid obstacle queries), generated nodes, expanded nodes\n")
    f.write("Comparison: lower value wins on each scenario where both algorithms succeeded.\n")
    f.write("Random map type omitted (no paired MxaStar run on record).\n")
    f.write("\n")
    f.write("Data sources:\n")
    for src in sources:
        if src.paired_csv is not None:
            rel = src.paired_csv.relative_to(REPO_ROOT)
            f.write(f"  - {src.map_type.upper()}: {rel}\n")
        else:
            rel_a = src.csv_a.relative_to(REPO_ROOT) if src.csv_a else ""
            rel_b = src.csv_b.relative_to(REPO_ROOT) if src.csv_b else ""
            f.write(f"  - {src.map_type.upper()}: {rel_a} + {rel_b}\n")
    f.write("\n")


def main() -> None:
    map_results: List[Tuple[str, ScenarioDict]] = []
    per_map_stats: List[Tuple[str, ComparisonStats]] = []

    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        write_header(f, MXA_VS_MXBAEMG_SOURCES)

        for source in MXA_VS_MXBAEMG_SOURCES:
            scenarios = load_map_scenarios(source)
            map_results.append((source.map_type, scenarios))
            stats = write_map_section(f, source.map_type, scenarios, source.label)
            per_map_stats.append((source.map_type, stats))

        combined = merge_all_scenarios(map_results)
        f.write(f"{'=' * 100}\n")
        f.write(
            f"GRAND TOTAL (all map types) | Total Scenarios Sampled: {len(combined)}\n"
        )
        f.write(
            "Pooled across room, maze, dao, city, warframe. "
            "Scenario keys are unique per map type.\n"
        )
        f.write("Per-map timeout counts (MxbaeMG / MxaStar):\n")
        for map_type, scenarios in map_results:
            sa, ta, _ = status_tally(scenarios, ALGO_A)
            sb, tb, _ = status_tally(scenarios, ALGO_B)
            total = len(scenarios)
            f.write(
                f"  - {map_type.upper():<9}: {total:>3} scenarios | "
                f"{ALGO_A} {ta} timeouts | {ALGO_B} {tb} timeouts\n"
            )
        f.write(f"{'=' * 100}\n")
        grand_stats = compare_scenarios(combined, ALGO_A, ALGO_B)
        write_comparison_block(f, ALGO_A, ALGO_B, grand_stats)
        f.write(f"{'=' * 100}\n")

    print(f"Summary written to: {OUTPUT_FILE.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
