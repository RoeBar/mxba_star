"""
Retry TIMEOUT scenarios from a benchmark_raw.csv with a longer timeout.

Usage (from repo root):
  python scripts/retry_timeout_scenarios.py \\
    --results tests/on_record/.../benchmark_raw.csv \\
    --scenarios tests/scenario_lists/final_project_scenarios.csv \\
    --algorithm MG_MultiEval \\
    --timeout 3600
"""

import argparse
import csv
import datetime
import os
import shutil
import sys
import time
from concurrent.futures import TimeoutError as FuturesTimeoutError
from concurrent.futures import as_completed
from typing import Any, Dict, List, Optional, Tuple, Type

from pebble import ProcessPool

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.benchmark_resumable import (
    CSV_HEADERS,
    discover_algorithm_names,
    load_results_from_raw_csv,
    resolve_algorithm_names,
    worker_process_scenario,
    write_benchmark_summary,
    _scen_start_goal_strings,
)


def resolve_repo_path(path: str) -> str:
    """Resolve a repo-relative or absolute path."""
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


def parse_scenario_index(list_file: str) -> Dict[int, Dict[str, Any]]:
    """Parse a scenario list CSV; index entries by 1-based instance id."""
    list_path = resolve_repo_path(list_file)
    if not os.path.exists(list_path):
        raise FileNotFoundError(f"Scenario list not found: {list_path}")

    index: Dict[int, Dict[str, Any]] = {}
    with open(list_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(
            (row for row in f if not row.strip().startswith("#")),
        )
        for row_num, row in enumerate(reader, start=1):
            map_file = row["map_file"].strip()
            start_parts = row["start"].strip().split("_")
            goal_parts = row["goal"].strip().split("_")
            is_3d = len(start_parts) == 3

            if is_3d:
                scen: Dict[str, Any] = {
                    "id": row_num,
                    "is_3d": True,
                    "start_col": int(start_parts[0]),
                    "start_row": int(start_parts[1]),
                    "start_z": int(start_parts[2]),
                    "goal_col": int(goal_parts[0]),
                    "goal_row": int(goal_parts[1]),
                    "goal_z": int(goal_parts[2]),
                }
            else:
                scen = {
                    "id": row_num,
                    "is_3d": False,
                    "start_row": int(start_parts[0]),
                    "start_col": int(start_parts[1]),
                    "goal_row": int(goal_parts[0]),
                    "goal_col": int(goal_parts[1]),
                }

            path_parts = map_file.replace("\\", "/").split("/")
            entry_map_type = path_parts[1] if len(path_parts) > 1 else "unknown"
            map_name = os.path.basename(map_file)
            map_path = resolve_repo_path(map_file)

            index[row_num] = {
                "map_path": map_path,
                "map_type": entry_map_type,
                "map_name": map_name,
                "scen": scen,
            }

    return index


def find_timeout_rows(results_path: str, algorithm: str) -> List[Dict[str, str]]:
    """Return one row per timed-out instance for the given algorithm."""
    seen: set[int] = set()
    timeouts: List[Dict[str, str]] = []

    with open(results_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["status"] != "TIMEOUT" or row["algorithm"] != algorithm:
                continue
            instance_id = int(float(row["instance"]))
            if instance_id in seen:
                continue
            seen.add(instance_id)
            timeouts.append(row)

    return timeouts


def default_retry_timeout(timeout_rows: List[Dict[str, str]]) -> int:
    """Default retry timeout: 2x prior recorded time, minimum 3600s."""
    if not timeout_rows:
        return 3600
    max_prior = max(float(row["time"]) for row in timeout_rows)
    return max(int(max_prior * 2), 3600)


def build_retry_tasks(
    timeout_rows: List[Dict[str, str]],
    scenario_index: Dict[int, Dict[str, Any]],
    algo_class: Type[Any],
    timeout_seconds: int,
) -> Tuple[List[tuple], List[str]]:
    """Build worker tasks and collect skip warnings."""
    tasks: List[tuple] = []
    warnings: List[str] = []

    for row in timeout_rows:
        instance_id = int(float(row["instance"]))
        entry = scenario_index.get(instance_id)
        if entry is None:
            warnings.append(f"Instance {instance_id}: not found in scenario list; skipped.")
            continue

        start_str, goal_str = _scen_start_goal_strings(entry["scen"])
        if (
            row["map"] != entry["map_name"]
            or row["start"] != start_str
            or row["goal"] != goal_str
        ):
            warnings.append(
                f"Instance {instance_id}: scenario list mismatch "
                f"(results map={row['map']!r} start={row['start']!r} goal={row['goal']!r} vs "
                f"list map={entry['map_name']!r} start={start_str!r} goal={goal_str!r}); skipped."
            )
            continue

        tasks.append((
            entry["map_path"],
            entry["map_type"],
            entry["map_name"],
            entry["scen"],
            [algo_class],
            timeout_seconds,
        ))

    return tasks, warnings


def _failure_row(
    entry: Dict[str, Any],
    algo_class: Type[Any],
    status: str,
    error_note: str,
    elapsed_time: float,
) -> Dict[str, Any]:
    scen = entry["scen"]
    start_str, goal_str = _scen_start_goal_strings(scen)
    return {
        "map_type": entry["map_type"],
        "instance": scen["id"],
        "algorithm": algo_class.__name__,
        "map": entry["map_name"],
        "start": start_str,
        "goal": goal_str,
        "time": elapsed_time,
        "cost": -1,
        "start_h": 0,
        "generated": 0,
        "expanded": 0,
        "expanded_forward": 0,
        "expanded_backward": 0,
        "walls_added": 0,
        "sensing": 0,
        "lazy_switch": 0,
        "local_generated": 0,
        "local_expanded": 0,
        "local_walls": 0,
        "direction_flip_count": 0,
        "optimal_cost_expected": -1,
        "status": status,
        "Error_Note": error_note,
    }


def run_retries(
    tasks: List[tuple],
    task_entries: List[Dict[str, Any]],
    algo_class: Type[Any],
    timeout_seconds: int,
    num_cores: int,
) -> List[Dict[str, Any]]:
    """Execute retry tasks and return one result dict per task."""
    if not tasks:
        return []

    results: List[Dict[str, Any]] = []
    with ProcessPool(max_workers=num_cores) as pool:
        futures: Dict[Any, Tuple[Dict[str, Any], tuple]] = {}
        for task, entry in zip(tasks, task_entries):
            future = pool.schedule(
                worker_process_scenario,
                args=[task],
                timeout=timeout_seconds + 2,
            )
            futures[future] = (entry, task)

        for future in as_completed(futures):
            entry, task = futures[future]
            instance_id = task[3]["id"]
            try:
                scenario_results = future.result()
                if scenario_results:
                    results.append(scenario_results[0])
                else:
                    results.append(_failure_row(
                        entry, algo_class, "ERROR", "Worker returned no results", 0.0,
                    ))
            except FuturesTimeoutError:
                results.append(_failure_row(
                    entry,
                    algo_class,
                    "TIMEOUT",
                    "SKIPPED: Hard OS Timeout",
                    float(timeout_seconds),
                ))
                print(f"  [Scen {instance_id:>4}] HARD TIMEOUT (OS killed at {timeout_seconds}s)")
            except Exception as exc:
                results.append(_failure_row(
                    entry, algo_class, "ERROR", f"Unexpected Error: {exc}", 0.0,
                ))
                print(f"  [Scen {instance_id:>4}] ERROR: {exc}")

    return results


def result_to_csv_row(data: Dict[str, Any]) -> Dict[str, str]:
    """Convert a worker result dict to CSV row strings."""
    row: Dict[str, str] = {}
    for header in CSV_HEADERS:
        value = data.get(header, "")
        row[header] = "" if value is None else str(value)
    return row


def patch_results_csv(
    results_path: str,
    algorithm: str,
    retry_results: List[Dict[str, Any]],
) -> int:
    """Replace rows in benchmark_raw.csv when retry status is not TIMEOUT."""
    updates: Dict[Tuple[int, str], Dict[str, Any]] = {}
    for data in retry_results:
        if data["status"] == "TIMEOUT":
            continue
        updates[(int(data["instance"]), algorithm)] = data

    if not updates:
        return 0

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{results_path}.bak.{timestamp}"
    shutil.copy2(results_path, backup_path)
    print(f"Backup written: {os.path.relpath(backup_path, PROJECT_ROOT).replace(chr(92), '/')}")

    patched_rows: List[Dict[str, str]] = []
    patched_count = 0
    with open(results_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (int(float(row["instance"])), row["algorithm"])
            if key in updates:
                patched_rows.append(result_to_csv_row(updates[key]))
                patched_count += 1
            else:
                patched_rows.append({h: row.get(h, "") for h in CSV_HEADERS})

    with open(results_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        writer.writerows(patched_rows)

    return patched_count


def format_wall_time(seconds: float) -> str:
    return str(datetime.timedelta(seconds=int(seconds)))


def print_summary(
    algorithm: str,
    timeout_seconds: int,
    retry_results: List[Dict[str, Any]],
    wall_seconds: float,
    patched_count: int,
) -> None:
    fixed = sum(1 for r in retry_results if r["status"] != "TIMEOUT")
    still_timeout = sum(1 for r in retry_results if r["status"] == "TIMEOUT")

    print("\n========== TIMEOUT RETRY SUMMARY ==========")
    print(f"Algorithm:     {algorithm}")
    print(f"Timeout used:  {timeout_seconds}s")
    print(f"Retried:       {len(retry_results)}")
    print(f"Fixed:         {fixed}  (TIMEOUT -> non-TIMEOUT)")
    print(f"Still timeout: {still_timeout}")
    print(f"Rows patched:  {patched_count}")
    print(f"Total wall:    {format_wall_time(wall_seconds)}")
    print("\nPer scenario:")
    for data in sorted(retry_results, key=lambda r: int(r["instance"])):
        inst = int(data["instance"])
        print(
            f"  inst {inst:>3}  {data['map']:<20}  "
            f"{data['start']} -> {data['goal']}  "
            f"{data['status']:<18}  {float(data['time']):.2f}s"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Re-run TIMEOUT scenarios with a longer timeout and patch benchmark_raw.csv.",
    )
    parser.add_argument(
        "--results",
        required=True,
        help="Path to benchmark_raw.csv to patch (repo-relative or absolute).",
    )
    parser.add_argument(
        "--scenarios",
        required=True,
        help="Original scenario list CSV used for the benchmark.",
    )
    parser.add_argument(
        "--algorithm",
        required=True,
        help="Algorithm registry key (e.g. MG_MultiEval, TD_MultiEvalLE).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Retry timeout in seconds (default: 2x prior timeout row time, min 3600).",
    )
    parser.add_argument(
        "--cores",
        type=int,
        default=1,
        help="Parallel worker processes (default: 1).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List timed-out scenarios only; do not execute or patch.",
    )
    parser.add_argument(
        "--regenerate-summary",
        action="store_true",
        help="Rewrite benchmark_summary.txt beside the results CSV after patching.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    results_path = resolve_repo_path(args.results)
    if not os.path.exists(results_path):
        print(f"error: results file not found: {results_path}", file=sys.stderr)
        return 1

    try:
        algo_classes = resolve_algorithm_names(args.algorithm)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if len(algo_classes) != 1:
        print("error: --algorithm must name exactly one algorithm.", file=sys.stderr)
        return 2

    algo_class = algo_classes[0]
    algorithm_name = algo_class.__name__

    if args.cores < 1:
        print("error: --cores must be >= 1", file=sys.stderr)
        return 2

    timeout_rows = find_timeout_rows(results_path, algorithm_name)
    if not timeout_rows:
        print(f"No TIMEOUT rows found for algorithm {algorithm_name!r}.")
        return 0

    retry_timeout = args.timeout if args.timeout is not None else default_retry_timeout(timeout_rows)
    if retry_timeout < 1:
        print("error: --timeout must be >= 1", file=sys.stderr)
        return 2

    prior_max = max(float(row["time"]) for row in timeout_rows)
    if retry_timeout <= prior_max:
        print(
            f"error: retry timeout ({retry_timeout}s) must be greater than "
            f"prior timeout ({prior_max}s).",
            file=sys.stderr,
        )
        return 2

    try:
        scenario_index = parse_scenario_index(args.scenarios)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    tasks, warnings = build_retry_tasks(
        timeout_rows, scenario_index, algo_class, retry_timeout,
    )
    for warning in warnings:
        print(f"[!] {warning}")

    print(f"Found {len(timeout_rows)} TIMEOUT scenario(s) for {algorithm_name}.")
    print(f"Retry timeout: {retry_timeout}s (prior max: {prior_max}s).")
    print(f"Queued {len(tasks)} scenario(s) to retry.\n")

    if args.dry_run:
        for row in timeout_rows:
            inst = int(float(row["instance"]))
            print(
                f"  inst {inst:>3}  {row['map']:<20}  "
                f"{row['start']} -> {row['goal']}  time={row['time']}s"
            )
        return 0

    if not tasks:
        print("No scenarios queued after validation; nothing to run.")
        return 1

    ordered_entries: List[Dict[str, Any]] = [
        scenario_index[task[3]["id"]] for task in tasks
    ]

    wall_start = time.perf_counter()
    print(f"========== RETRYING TIMEOUT SCENARIOS (cores: {args.cores}) ==========")
    retry_results = run_retries(
        tasks, ordered_entries, algo_class, retry_timeout, args.cores,
    )
    wall_seconds = time.perf_counter() - wall_start

    patched_count = patch_results_csv(results_path, algorithm_name, retry_results)

    if args.regenerate_summary:
        summary_path = os.path.join(os.path.dirname(results_path), "benchmark_summary.txt")
        merged = load_results_from_raw_csv(results_path)
        algo_names = discover_algorithm_names(merged)
        write_benchmark_summary(merged, algo_names, summary_path)
        print(
            f"Summary regenerated: "
            f"{os.path.relpath(summary_path, PROJECT_ROOT).replace(chr(92), '/')}"
        )

    print_summary(algorithm_name, retry_timeout, retry_results, wall_seconds, patched_count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
