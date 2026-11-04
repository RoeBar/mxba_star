import argparse
import csv
import datetime
import os
import shutil
import sys
import time
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, CancelledError, TimeoutError, wait
from itertools import combinations
from typing import Any, Dict, List, Optional, Set, Tuple, Type

from pebble import ProcessExpired, ProcessPool

# ==========================================
# BULLETPROOF PATH RESOLUTION (before any repo-root imports)
# ==========================================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from algorithms.AStar import AStar
from algorithms.SearchAlgorithm import AlgorithmTimeout
from core.algorithm_registry import ALGORITHM_MAP
from core.benchmark.generate_scenario_list import discover_directories, find_scenario_path
from core.data_structures.Node import Node
from core.map_loader import load_3d_vxl_to_1d_array, load_map_to_grid
from core.scen_parser import ScenParser

CSV_HEADERS = [
    'map_type', 'instance', 'algorithm', 'map', 'start', 'goal',
    'time', 'cost', 'start_h', 'generated', 'expanded',
    'expanded_forward', 'expanded_backward', 'walls_added', 'sensing',
    'lazy_switch', 'local_generated', 'local_expanded', 'local_walls',
    'direction_flip_count', 'optimal_cost_expected', 'status', 'Error_Note'
]

_INT_CSV_FIELDS = {
    'instance', 'cost', 'start_h', 'generated', 'expanded',
    'expanded_forward', 'expanded_backward', 'walls_added', 'sensing',
    'lazy_switch', 'local_generated', 'local_expanded', 'local_walls',
    'direction_flip_count', 'optimal_cost_expected',
}
_FLOAT_CSV_FIELDS = {'time'}


def resolve_algorithm_names(names_csv: str) -> List[Type[Any]]:
    """Comma-separated registry keys (e.g. MxaStar,MxbaMG)."""
    parts = [p.strip() for p in names_csv.split(",") if p.strip()]
    if not parts:
        raise ValueError("--algorithms must list at least one name.")
    out: List[Type[Any]] = []
    valid = ", ".join(sorted(ALGORITHM_MAP))
    for name in parts:
        cls = ALGORITHM_MAP.get(name)
        if cls is None:
            raise ValueError(f"Unknown algorithm {name!r}. Valid: {valid}")
        out.append(cls)
    return out


def resolve_map_types(argv_values: Optional[List[str]]) -> Optional[frozenset[str]]:
    """None = no filter (all types). Non-empty = case-insensitive allowed set."""
    if not argv_values:
        return None
    normalized = {t.strip().lower() for t in argv_values if t.strip()}
    if not normalized:
        return None
    return frozenset(normalized)


def _scen_coords_match(parsed: Dict[str, Any], scen: Dict[str, Any]) -> bool:
    if scen.get('is_3d'):
        return (
            parsed['start_col'] == scen['start_col']
            and parsed['start_row'] == scen['start_row']
            and parsed['start_z'] == scen['start_z']
            and parsed['goal_col'] == scen['goal_col']
            and parsed['goal_row'] == scen['goal_row']
            and parsed['goal_z'] == scen['goal_z']
        )
    return (
        parsed['start_row'] == scen['start_row']
        and parsed['start_col'] == scen['start_col']
        and parsed['goal_row'] == scen['goal_row']
        and parsed['goal_col'] == scen['goal_col']
    )


def lookup_optimal_cost_from_scen(map_path: str, scen: Dict[str, Any]) -> Optional[float]:
    path_parts = map_path.replace('\\', '/').split('/')
    maps_idx = next((i for i, p in enumerate(path_parts) if p == 'maps'), None)
    if maps_idx is None or maps_idx + 1 >= len(path_parts):
        return None
    map_type = path_parts[maps_idx + 1]
    _map_dir, scen_dir = discover_directories(map_type)
    if not scen_dir:
        return None
    scen_path = find_scenario_path(scen_dir, os.path.basename(map_path))
    if not scen_path:
        return None
    for parsed in ScenParser.parse(scen_path):
        if _scen_coords_match(parsed, scen):
            return float(parsed['optimal_cost'])
    return None


def _scen_start_goal_strings(scen: Dict[str, Any]) -> Tuple[str, str]:
    if scen.get('is_3d', False):
        start_str = f"{scen['start_col']}_{scen['start_row']}_{scen['start_z']}"
        goal_str = f"{scen['goal_col']}_{scen['goal_row']}_{scen['goal_z']}"
    else:
        start_str = f"{scen['start_row']}_{scen['start_col']}"
        goal_str = f"{scen['goal_row']}_{scen['goal_col']}"
    return start_str, goal_str


def _row_to_result_dict(row: Dict[str, str]) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    for key, val in row.items():
        if key in _INT_CSV_FIELDS:
            data[key] = int(float(val)) if val != '' else 0
        elif key in _FLOAT_CSV_FIELDS:
            data[key] = float(val) if val != '' else 0.0
        else:
            data[key] = val
    return data


def load_results_from_raw_csv(path: str) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Load benchmark_raw.csv into the nested results structure used by the runner."""
    results: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))
    with open(path, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            instance_id = int(float(row['instance']))
            algo_name = row['algorithm']
            map_type = row['map_type']
            map_name = row['map']
            key = f"{map_name}_{instance_id}"
            results[map_type][key][algo_name] = _row_to_result_dict(row)
    return results


def merge_results(
    base: Dict[str, Dict[str, Dict[str, Any]]],
    extra: Dict[str, Dict[str, Dict[str, Any]]],
) -> List[str]:
    """Merge extra results into base. On duplicate (map_type, scenario, algorithm), keep base."""
    warnings: List[str] = []
    for map_type, scenarios in extra.items():
        for key, algos in scenarios.items():
            for algo_name, data in algos.items():
                if algo_name in base[map_type][key]:
                    warnings.append(
                        f"Duplicate skipped: map_type={map_type!r}, scenario={key!r}, "
                        f"algorithm={algo_name!r}"
                    )
                    continue
                base[map_type][key][algo_name] = data
    return warnings


def discover_algorithm_names(results: Dict[str, Dict[str, Dict[str, Any]]]) -> List[str]:
    names: Set[str] = set()
    for scenarios in results.values():
        for scen_data in scenarios.values():
            names.update(scen_data.keys())
    return sorted(names)


def write_benchmark_summary(
    results: Dict[str, Dict[str, Dict[str, Any]]],
    algo_names: List[str],
    output_path: str,
) -> None:
    with open(output_path, 'w') as f:
        for map_type, scenarios_dict in results.items():
            total_scenarios = len(scenarios_dict)
            if total_scenarios == 0:
                continue

            f.write(f"{'=' * 100}\n")
            f.write(f"Map Type: {map_type.upper()} | Total Scenarios Sampled: {total_scenarios}\n")
            f.write(f"{'=' * 100}\n")

            pairs = list(combinations(algo_names, 2))
            for algo_a, algo_b in pairs:
                valid_runs = 0
                metrics = ['sensing', 'generated', 'expanded']
                stats = {
                    m: {
                        'a_wins': 0,
                        'b_wins': 0,
                        'ties': 0,
                        'a_margins': [],
                        'b_margins': [],
                        'a_vals': [],
                        'b_vals': [],
                    }
                    for m in metrics
                }

                for scen_data in scenarios_dict.values():
                    data_a = scen_data.get(algo_a)
                    data_b = scen_data.get(algo_b)

                    if data_a and data_b and data_a['status'] == 'SUCCESS' and data_b['status'] == 'SUCCESS':
                        valid_runs += 1
                        for m in metrics:
                            val_a = data_a[m]
                            val_b = data_b[m]
                            stats[m]['a_vals'].append(val_a)
                            stats[m]['b_vals'].append(val_b)
                            if val_a < val_b:
                                stats[m]['a_wins'] += 1
                                if val_b > 0:
                                    stats[m]['a_margins'].append(((val_b - val_a) / val_b) * 100)
                            elif val_b < val_a:
                                stats[m]['b_wins'] += 1
                                if val_a > 0:
                                    stats[m]['b_margins'].append(((val_a - val_b) / val_a) * 100)
                            else:
                                stats[m]['ties'] += 1

                f.write(f"Pair: {algo_a} (A) vs {algo_b} (B) | Shared Valid Runs: {valid_runs}\n")
                f.write(f"{'-' * 100}\n")
                f.write(
                    f"{'Metric':<12} | {'A Wins':<6} | {'B Wins':<6} | {'Ties':<4} | "
                    f"{'A Mean':<9} | {'B Mean':<9} | {'A Avg Margin (%)':<16} | {'B Avg Margin (%)':<16}\n"
                )
                f.write(f"{'-' * 100}\n")

                if valid_runs > 0:
                    for m in metrics:
                        a_wins, b_wins, ties = stats[m]['a_wins'], stats[m]['b_wins'], stats[m]['ties']
                        a_margin_avg = (
                            sum(stats[m]['a_margins']) / len(stats[m]['a_margins'])
                            if stats[m]['a_margins'] else 0
                        )
                        b_margin_avg = (
                            sum(stats[m]['b_margins']) / len(stats[m]['b_margins'])
                            if stats[m]['b_margins'] else 0
                        )
                        a_margin_str = f"saved {a_margin_avg:>4.1f}%" if a_wins > 0 else "-"
                        b_margin_str = f"saved {b_margin_avg:>4.1f}%" if b_wins > 0 else "-"
                        av = stats[m]['a_vals']
                        bv = stats[m]['b_vals']
                        a_mean = sum(av) / len(av) if av else 0.0
                        b_mean = sum(bv) / len(bv) if bv else 0.0
                        f.write(
                            f"{m.capitalize():<12} | {a_wins:<6} | {b_wins:<6} | {ties:<4} | "
                            f"{a_mean:>9.2f} | {b_mean:>9.2f} | {a_margin_str:<16} | {b_margin_str:<16}\n"
                        )
                else:
                    f.write("(No common successful runs to compare)\n")
                f.write("\n")

            f.write(f"{'-' * 100}\n")
            f.write(
                f"Algorithm Status Tally ({map_type.capitalize()} - "
                f"{total_scenarios} Total Scenarios Sampled):\n"
            )

            for name in algo_names:
                succeeded = sum(
                    1 for scen in scenarios_dict.values()
                    if scen.get(name, {}).get('status') == 'SUCCESS'
                )
                timeouts = sum(
                    1 for scen in scenarios_dict.values()
                    if scen.get(name, {}).get('status') == 'TIMEOUT'
                )
                subopts = sum(
                    1 for scen in scenarios_dict.values()
                    if scen.get(name, {}).get('status') == 'SUBOPTIMAL_ERROR'
                )
                errors = sum(
                    1 for scen in scenarios_dict.values()
                    if scen.get(name, {}).get('status') == 'ERROR'
                )
                f.write(
                    f" * {name:<10}: {succeeded:>3} Succeeded | {timeouts:>2} Timeouts | "
                    f"{subopts:>2} Suboptimal | {errors:>2} Errors\n"
                )
            f.write(f"{'=' * 100}\n\n")


# ==========================================
# MULTIPROCESSING WORKER LOGIC
# ==========================================
_worker_map_cache: Dict[str, Tuple[Any, Tuple]] = {}


def _get_worker_map(map_path: str, is_3d: bool) -> Tuple[Any, Tuple]:
    """Loads and caches the map, returning both the grid and dimensions."""
    if map_path not in _worker_map_cache:
        if is_3d:
            grid, dimensions = load_3d_vxl_to_1d_array(map_path)
            _worker_map_cache[map_path] = (grid, dimensions)
        else:
            grid = load_map_to_grid(map_path)
            dimensions = (len(grid[0]) if grid else 0, len(grid))
            _worker_map_cache[map_path] = (grid, dimensions)

    return _worker_map_cache[map_path]


def _worker_baseline(
    grid_map: List,
    start_pos: tuple,
    goal_pos: tuple,
    dimensions: tuple,
    timeout_seconds: int,
) -> int:
    """Returns 4-way A* path cost on the real grid (-1 unreachable, -2 timeout)."""
    algo = AStar(grid_map, start_pos, goal_pos, dimensions=dimensions)
    algo.visualize = False
    vs, vg = Node(start_pos), Node(goal_pos)
    generator = algo.search(vs, vg)

    final_state = None
    start_time = time.perf_counter()

    try:
        while True:
            if time.perf_counter() - start_time > timeout_seconds:
                return -2
            final_state = next(generator)
            if final_state and (
                final_state.get('path') or final_state.get('status') == 'INVALID_SCENARIO'
            ):
                break
    except StopIteration as e:
        if e.value:
            final_state = e.value

    if final_state and final_state.get('cost') != -1:
        return int(final_state['cost'])
    return -1


def _peak_commit_mb() -> int:
    """Peak commit charge of this process, in MiB. 0 if it cannot be read."""
    if os.name != "nt":
        return 0
    import ctypes
    import ctypes.wintypes as wt

    class _PMC(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            )
        ]

    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    # argtypes required: without them the 64-bit process handle is truncated and the call fails.
    info = ctypes.windll.psapi.GetProcessMemoryInfo
    info.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
    info.restype = wt.BOOL
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    if not info(handle, ctypes.byref(pmc), pmc.cb):
        return 0
    return int(pmc.PeakPagefileUsage // (1024 * 1024))


def _ensure_progress_log(path: str) -> None:
    if os.path.exists(path):
        return
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write("timestamp,pid,instance,algorithm,event,elapsed_s,peak_commit_mb\n")


def _append_progress(
    path: str,
    instance_id: int,
    algorithm: str,
    event: str,
    elapsed_s: float,
) -> None:
    """One line in the run folder. A logging failure must not fail the search."""
    if not path:
        return
    line = (
        f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S},{os.getpid()},{instance_id},"
        f"{algorithm},{event},{elapsed_s:.2f},{_peak_commit_mb()}\n"
    )
    try:
        with open(path, "a", encoding="utf-8", newline="") as handle:
            handle.write(line)
    except OSError:
        return


def worker_process_scenario(args: tuple) -> List[Dict[str, Any]]:
    map_path, map_type, map_name, scen, algorithms, timeout_seconds, *extra = args
    progress_path = extra[0] if extra else ""
    scenario_t0 = time.perf_counter()

    is_3d = scen.get('is_3d', False)
    grid_map, dimensions = _get_worker_map(map_path, is_3d)

    if is_3d:
        start_pos = (scen['start_col'], scen['start_row'], scen['start_z'])
        goal_pos = (scen['goal_col'], scen['goal_row'], scen['goal_z'])
        w, h, d = dimensions
        start_idx = start_pos[2] * (w * h) + start_pos[1] * w + start_pos[0]
        goal_idx = goal_pos[2] * (w * h) + goal_pos[1] * w + goal_pos[0]
        start_is_wall = grid_map[start_idx] != 0
        goal_is_wall = grid_map[goal_idx] != 0
    else:
        start_pos = (scen['start_row'], scen['start_col'])
        goal_pos = (scen['goal_row'], scen['goal_col'])
        start_cell = grid_map[start_pos[0]][start_pos[1]]
        goal_cell = grid_map[goal_pos[0]][goal_pos[1]]
        unpassable = ['@', 'O', 'T', 'W', 1]
        start_is_wall = start_cell in unpassable
        goal_is_wall = goal_cell in unpassable

    instance_id = scen['id']

    def _prog(algorithm: str, event: str) -> None:
        _append_progress(
            progress_path, instance_id, algorithm, event,
            time.perf_counter() - scenario_t0,
        )

    _prog("-", "scenario_start")

    if start_is_wall or goal_is_wall:
        results = []
        start_str = "_".join(map(str, start_pos))
        goal_str = "_".join(map(str, goal_pos))
        for AlgoClass in algorithms:
            results.append({
                'map_type': map_type, 'instance': instance_id, 'algorithm': AlgoClass.__name__,
                'map': map_name, 'start': start_str, 'goal': goal_str,
                'time': 0.0, 'cost': -1, 'status': "INVALID_SCENARIO",
                'Error_Note': "SKIPPED: Start or Goal is trapped inside a wall.",
                'optimal_cost_expected': -1,
            })
        _prog("-", "scenario_end")
        return results

    # Always use live 4-way A* — scen/CSV optimal_cost is often octile/diagonal (Moving AI).
    _prog("AStar", "start")
    baseline_cost = _worker_baseline(
        grid_map, start_pos, goal_pos, dimensions, timeout_seconds
    )
    _prog("AStar", "end")

    results = []
    start_str = "_".join(map(str, start_pos))
    goal_str = "_".join(map(str, goal_pos))

    def _algo_row(algo, algo_name, elapsed_time, cost, status, error_note):
        return {
            'map_type': map_type,
            'instance': instance_id,
            'algorithm': algo_name,
            'map': map_name,
            'start': start_str,
            'goal': goal_str,
            'time': round(elapsed_time, 5),
            'cost': cost,
            'start_h': getattr(algo, 'start_h', 0),
            'generated': getattr(algo, 'nodes_generated', 0),
            'expanded': getattr(algo, 'nodes_expanded', 0),
            'expanded_forward': getattr(algo, 'expanded_f', 0),
            'expanded_backward': getattr(algo, 'expanded_b', 0),
            'walls_added': len(getattr(algo, 'wall_list', [])),
            'sensing': len(getattr(algo, 'sensing', [])),
            'lazy_switch': getattr(algo, 'lazy_switch', 0),
            'local_generated': getattr(algo, 'local_generated', 0),
            'local_expanded': getattr(algo, 'local_expanded', 0),
            'local_walls': getattr(algo, 'local_walls', 0),
            'direction_flip_count': getattr(algo, 'direction_flip_count', 0),
            'optimal_cost_expected': baseline_cost,
            'status': status,
            'Error_Note': error_note,
        }

    for AlgoClass in algorithms:
        _prog(AlgoClass.__name__, "start")
        start_time = time.perf_counter()
        algo = AlgoClass(grid_map, start_pos, goal_pos, dimensions=dimensions)
        algo.visualize = False
        algo.deadline = start_time + timeout_seconds

        vs, vg = Node(start_pos), Node(goal_pos)
        generator = algo.search(vs, vg)
        final_state = None
        timeout_triggered = False

        try:
            while True:
                if time.perf_counter() - start_time > timeout_seconds:
                    timeout_triggered = True
                    break
                final_state = next(generator)
                if final_state and (
                    final_state.get('path') or final_state.get('status') == 'INVALID_SCENARIO'
                ):
                    break
        except StopIteration as e:
            if e.value:
                final_state = e.value
        except AlgorithmTimeout:
            timeout_triggered = True
        except Exception as e:
            elapsed_time = time.perf_counter() - start_time
            results.append(_algo_row(
                algo, AlgoClass.__name__, elapsed_time, -1,
                "ERROR", f"Unexpected Error: {e}",
            ))
            _prog(AlgoClass.__name__, "end")
            continue

        elapsed_time = time.perf_counter() - start_time
        cost = final_state.get('cost', -1) if final_state else -1

        status = "SUCCESS"
        error_note = ""

        if final_state and final_state.get('status') == 'INVALID_SCENARIO':
            status = "INVALID_SCENARIO"
            error_note = "SKIPPED: Start or Goal is trapped inside a wall."
            cost = -1
        elif baseline_cost == -2:
            status = "TIMEOUT"
            error_note = f"SKIPPED: Baseline A* timed out ({timeout_seconds}s)."
            cost = -1
        elif timeout_triggered or cost == 'TIMEOUT':
            status = "TIMEOUT"
            error_note = f"SKIPPED: Algorithm timeout exceeded ({timeout_seconds}s)."
            cost = -1
        elif baseline_cost == -1:
            if cost == -1:
                status = "SUCCESS"
                error_note = "Valid: Both baseline and algorithm correctly proved no path exists."
            else:
                status = "SUBOPTIMAL_ERROR"
                error_note = (
                    f"FATAL ERROR: Baseline proved unreachable, but algorithm "
                    f"hallucinated a path of cost {cost}!"
                )
        elif cost == -1:
            status = "SUBOPTIMAL_ERROR"
            error_note = (
                f"ERROR: Algorithm failed to find a path, but true optimal cost is {baseline_cost}."
            )
        elif cost != baseline_cost:
            status = "SUBOPTIMAL_ERROR"
            error_note = f"ERROR: Expected true A* cost {baseline_cost}, found {cost}."

        results.append(_algo_row(
            algo, AlgoClass.__name__, elapsed_time, cost, status, error_note
        ))
        _prog(AlgoClass.__name__, "end")

    _prog("-", "scenario_end")
    return results


# ==========================================
# RESUMABLE LIST-MODE BENCHMARK RUNNER
# ==========================================
class ResumableListBenchmarkRunner:
    def __init__(
        self,
        algorithms: List[Type],
        list_file: str,
        map_types: Optional[List[str]] = None,
        num_cores: int = 2,
        timeout_seconds: int = 300,
        run_name: str = "",
        resume: bool = False,
        max_cost_allowed: float = 250.0,
    ):
        self.algorithms = algorithms
        self.list_file = list_file
        self.map_types = map_types
        self._map_type_filter = resolve_map_types(map_types)
        self._types_in_list_file: Set[str] = set()
        self.num_cores = num_cores
        self.timeout_seconds = timeout_seconds
        self.resume = resume
        self.max_cost_allowed = max_cost_allowed

        base_tests_dir = os.path.join(PROJECT_ROOT, "tests", "benchmark_runs")

        if resume:
            if not run_name:
                raise ValueError("--run-name is required when using --resume.")
            self.run_dir = os.path.join(base_tests_dir, run_name)
            if not os.path.isdir(self.run_dir):
                raise FileNotFoundError(
                    f"Resume run directory not found: {self.run_dir}"
                )
        else:
            if not run_name:
                folder_name = "run_" + datetime.datetime.now().strftime("%Y%m%d_%Hh%Mm%Ss")
            else:
                folder_name = run_name
            self.run_dir = os.path.join(base_tests_dir, folder_name)
            if os.path.exists(self.run_dir):
                self.run_dir += "_" + datetime.datetime.now().strftime("%Y%m%d_%Hh%Mm%Ss")
            os.makedirs(self.run_dir, exist_ok=True)

        self.raw_output_file = os.path.join(self.run_dir, "benchmark_raw.csv")
        self.summary_output_file = os.path.join(self.run_dir, "benchmark_summary.txt")

        self.results: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))
        self._completed_from_csv: Set[Tuple[int, str]] = set()
        self._completed_tasks = 0
        self._total_tasks = 0
        self._bench_start_time = 0.0

        if resume:
            self._load_completed_from_csv()
        else:
            self._init_csv()

    def _init_csv(self) -> None:
        with open(self.raw_output_file, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADERS)

    def _log_to_csv(self, data: Dict[str, Any]) -> None:
        row = [data.get(h, 0) for h in CSV_HEADERS]
        with open(self.raw_output_file, mode='a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(row)

    def _load_completed_from_csv(self) -> None:
        if not os.path.exists(self.raw_output_file):
            print(f"    Resume: no existing CSV at {self.raw_output_file}; starting fresh log.")
            self._init_csv()
            return

        kept_rows: List[Dict[str, str]] = []
        timeout_count = 0
        with open(self.raw_output_file, newline='') as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or CSV_HEADERS)
            for row in reader:
                if row.get('status') == 'TIMEOUT':
                    timeout_count += 1
                    continue
                instance_id = int(float(row['instance']))
                self._completed_from_csv.add((instance_id, row['algorithm']))
                kept_rows.append(row)

        if timeout_count > 0:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = f"{self.raw_output_file}.bak.{timestamp}"
            shutil.copy2(self.raw_output_file, backup_path)
            backup_rel = os.path.relpath(backup_path, PROJECT_ROOT).replace('\\', '/')
            print(f"    Backup written: {backup_rel}")

            with open(self.raw_output_file, mode='w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(kept_rows)

            print(
                f"    Will retry {timeout_count} TIMEOUT (instance, algorithm) pair(s)."
            )

        loaded = load_results_from_raw_csv(self.raw_output_file)
        merge_results(self.results, loaded)

        print(
            f"    Found {len(self._completed_from_csv)} completed "
            f"(instance, algorithm) pairs in CSV."
        )

    def _format_eta(self) -> str:
        if self._completed_tasks == 0 or self._total_tasks == 0:
            return ""
        return f"[{self._completed_tasks}/{self._total_tasks} completed]"

    def _map_type_filter_label(self) -> str:
        if self._map_type_filter is None:
            return "(all types in list file)"
        return ", ".join(t for t in (self.map_types or []) if t.strip())

    def _parse_list_file(self) -> List[Dict[str, Any]]:
        list_path = (
            os.path.join(PROJECT_ROOT, self.list_file)
            if not os.path.isabs(self.list_file)
            else self.list_file
        )

        if not os.path.exists(list_path):
            raise FileNotFoundError(f"List file not found: {list_path}")

        entries: List[Dict[str, Any]] = []
        skipped_over_max_cost = 0
        unknown_cost_included = 0
        types_in_file: Set[str] = set()

        with open(list_path, newline='') as f:
            reader = csv.DictReader(
                (row for row in f if not row.strip().startswith('#')),
            )
            for row_num, row in enumerate(reader, start=1):
                map_file = row['map_file'].strip()
                start_parts = row['start'].strip().split('_')
                goal_parts = row['goal'].strip().split('_')

                is_3d = len(start_parts) == 3

                if is_3d:
                    scen = {
                        'id': row_num,
                        'is_3d': True,
                        'start_col': int(start_parts[0]),
                        'start_row': int(start_parts[1]),
                        'start_z': int(start_parts[2]),
                        'goal_col': int(goal_parts[0]),
                        'goal_row': int(goal_parts[1]),
                        'goal_z': int(goal_parts[2]),
                        'optimal_cost': 0.0,
                    }
                else:
                    scen = {
                        'id': row_num,
                        'is_3d': False,
                        'start_row': int(start_parts[0]),
                        'start_col': int(start_parts[1]),
                        'goal_row': int(goal_parts[0]),
                        'goal_col': int(goal_parts[1]),
                        'optimal_cost': 0.0,
                    }

                path_parts = map_file.replace('\\', '/').split('/')
                entry_map_type = path_parts[1] if len(path_parts) > 1 else "unknown"
                types_in_file.add(entry_map_type)
                if (
                    self._map_type_filter is not None
                    and entry_map_type.lower() not in self._map_type_filter
                ):
                    continue

                map_name = os.path.basename(map_file)
                map_path = (
                    os.path.join(PROJECT_ROOT, map_file)
                    if not os.path.isabs(map_file)
                    else map_file
                )

                optimal_cost: Optional[float] = None
                if 'optimal_cost' in row and row['optimal_cost'].strip():
                    optimal_cost = float(row['optimal_cost'])
                else:
                    optimal_cost = lookup_optimal_cost_from_scen(map_path, scen)

                if optimal_cost is None:
                    unknown_cost_included += 1
                elif optimal_cost > self.max_cost_allowed:
                    skipped_over_max_cost += 1
                    continue
                else:
                    # Used only for --max-cost filtering (may be octile; not used as baseline).
                    scen['scen_reference_cost'] = optimal_cost

                entries.append({
                    'map_path': map_path,
                    'map_type': entry_map_type,
                    'map_name': map_name,
                    'scen': scen,
                })

        if skipped_over_max_cost or unknown_cost_included:
            print(
                f"    Cost filter (max {self.max_cost_allowed}): "
                f"skipped {skipped_over_max_cost} over limit; "
                f"{unknown_cost_included} included with unknown optimal cost."
            )

        self._types_in_list_file = types_in_file
        return entries

    def _log_failure_rows(
        self,
        map_type: str,
        map_name: str,
        instance_id: int,
        scen: Dict[str, Any],
        pending_algos: List[Type],
        status: str,
        error_note: str,
        elapsed_time: float = 0.0,
    ) -> None:
        start_str, goal_str = _scen_start_goal_strings(scen)
        for AlgoClass in pending_algos:
            data = {
                'map_type': map_type,
                'instance': instance_id,
                'algorithm': AlgoClass.__name__,
                'map': map_name,
                'start': start_str,
                'goal': goal_str,
                'time': elapsed_time,
                'cost': -1,
                'status': status,
                'Error_Note': error_note,
                'optimal_cost_expected': -1,
            }
            self._log_to_csv(data)
            self.results[map_type][f"{map_name}_{instance_id}"][AlgoClass.__name__] = data

    def execute(self) -> None:
        mode_label = "RESUME" if self.resume else "LIST"
        print(f"========== STARTING {mode_label} BENCHMARK (Cores: {self.num_cores}) ==========")
        print(f"    List file: {self.list_file}")
        print(f"    Map type filter: {self._map_type_filter_label()}")
        print(f"    Max optimal cost allowed: {self.max_cost_allowed}")
        print(f"    Output: {self.run_dir}")
        self._bench_start_time = time.perf_counter()

        entries = self._parse_list_file()
        if not entries:
            if self._map_type_filter is not None:
                print(
                    f"    No scenarios matched map type filter: "
                    f"{self._map_type_filter_label()}"
                )
                if self._types_in_list_file:
                    print(
                        f"    Types present in list file: "
                        f"{', '.join(sorted(self._types_in_list_file))}"
                    )
            else:
                print(
                    "    No scenarios matched filters "
                    "(check list file and --max-cost)."
                )
            self.generate_summary()
            return

        groups = defaultdict(list)
        for entry in entries:
            groups[entry['map_path']].append(entry)

        progress_path = os.path.join(self.run_dir, "worker_progress.log")

        all_tasks: List[tuple] = []
        for map_path, group in groups.items():
            map_type = group[0]['map_type']
            map_name = group[0]['map_name']
            for e in group:
                scen = e['scen']
                pending_algos = [
                    A for A in self.algorithms
                    if (scen['id'], A.__name__) not in self._completed_from_csv
                ]
                if not pending_algos:
                    continue
                all_tasks.append((
                    e['map_path'], map_type, map_name, scen, pending_algos,
                    self.timeout_seconds, progress_path,
                ))

        self._total_tasks = len(all_tasks)
        matched_types = sorted({e['map_type'] for e in entries})
        loaded_msg = f"    Loaded {len(entries)} scenario(s)"
        if matched_types:
            loaded_msg += f" (types: {', '.join(matched_types)})"
        loaded_msg += "."
        print(loaded_msg)
        print(f"    Queued {self._total_tasks} scenario task(s) to run.\n")

        if self._total_tasks == 0:
            print("    All tasks already completed; regenerating summary only.")
            self.generate_summary()
            return

        _ensure_progress_log(progress_path)

        for map_path, group in groups.items():
            map_type = group[0]['map_type']
            map_name = group[0]['map_name']
            map_tasks = [t for t in all_tasks if t[0] == map_path]
            if not map_tasks:
                continue

            print(f"\n>> Map Type: {map_type} | Map: {map_name} | Queued Tasks: {len(map_tasks)}")

            with ProcessPool(max_workers=self.num_cores) as pool:
                futures = {}
                scheduled_at: Dict[Any, float] = {}
                for task in map_tasks:
                    future = pool.schedule(
                        worker_process_scenario, args=[task], timeout=self.timeout_seconds + 2
                    )
                    futures[future] = task
                    scheduled_at[future] = time.perf_counter()

                logged_lost: Set[Any] = set()
                pending = set(futures)
                while pending:
                    done, pending = wait(pending, timeout=600, return_when=FIRST_COMPLETED)
                    now = time.perf_counter()
                    if not done:
                        parts = [
                            f"{futures[fut][3]['id']}:{now - scheduled_at[fut]:.0f}s"
                            for fut in sorted(pending, key=lambda item: futures[item][3]['id'])
                        ]
                        print(
                            f"  [heartbeat] pending {len(pending)}: {', '.join(parts)}",
                            flush=True,
                        )
                        for fut in list(pending):
                            n_algos = len(futures[fut][4])
                            limit = self.timeout_seconds * (n_algos + 1) + 600
                            elapsed = now - scheduled_at[fut]
                            if elapsed <= limit:
                                continue
                            fut.cancel()
                            logged_lost.add(fut)
                            pending.discard(fut)
                            task = futures[fut]
                            scen = task[3]
                            instance_id = scen['id']
                            note = (
                                f"ERROR: worker lost (no result, no expiration) "
                                f"since_scheduled={elapsed:.0f}s"
                            )
                            print(f"  [Scen {instance_id:>4} Failed] {note}")
                            self._log_failure_rows(
                                map_type, map_name, instance_id, scen, task[4],
                                "ERROR", note, elapsed_time=round(elapsed, 2),
                            )
                            self._completed_tasks += 1
                            print(f"  {self._format_eta()}")
                        continue

                    for future in done:
                        if future in logged_lost:
                            continue
                        task = futures[future]
                        scen_info = task[3]
                        instance_id = scen_info['id']
                        pending_algos = task[4]

                        try:
                            scenario_results = future.result()
                            print(f"  [Scen {instance_id:>4} Done]  ", end="")

                            for data in scenario_results:
                                self._log_to_csv(data)
                                self.results[data['map_type']][f"{data['map']}_{data['instance']}"][
                                    data['algorithm']
                                ] = data
                                algo_str = f"{data['algorithm']}: {data['status']}"
                                print(f"{algo_str:<25} ({data['time']:>5.2f}s) | ", end="")
                            self._completed_tasks += 1
                            print(self._format_eta())

                        except TimeoutError:
                            print(
                                f"  [Scen {instance_id:>4} Failed] HARD TIMEOUT "
                                f"(OS killed at {self.timeout_seconds}s)"
                            )
                            self._log_failure_rows(
                                map_type, map_name, instance_id, scen_info, pending_algos,
                                "TIMEOUT", "SKIPPED: Hard OS Timeout",
                                elapsed_time=float(self.timeout_seconds),
                            )
                            self._completed_tasks += 1
                            print(f"  {self._format_eta()}")

                        except ProcessExpired as e:
                            elapsed = time.perf_counter() - scheduled_at[future]
                            code = int(e.exitcode or 0)
                            note = (
                                f"WORKER DIED: exitcode={code} (0x{code & 0xFFFFFFFF:08X}) "
                                f"pid={e.pid} at={datetime.datetime.now():%Y-%m-%d %H:%M:%S} "
                                f"since_scheduled={elapsed:.0f}s"
                            )
                            print(f"  [Scen {instance_id:>4} Failed] {note}")
                            self._log_failure_rows(
                                map_type, map_name, instance_id, scen_info, pending_algos,
                                "ERROR", note, elapsed_time=round(elapsed, 2),
                            )
                            self._completed_tasks += 1
                            print(f"  {self._format_eta()}")

                        except CancelledError:
                            if future in logged_lost:
                                continue
                            elapsed = time.perf_counter() - scheduled_at[future]
                            note = (
                                f"ERROR: worker lost (no result, no expiration) "
                                f"since_scheduled={elapsed:.0f}s"
                            )
                            print(f"  [Scen {instance_id:>4} Failed] {note}")
                            self._log_failure_rows(
                                map_type, map_name, instance_id, scen_info, pending_algos,
                                "ERROR", note, elapsed_time=round(elapsed, 2),
                            )
                            self._completed_tasks += 1
                            print(f"  {self._format_eta()}")

                        except Exception as e:
                            print(f"  [Scen {instance_id:>4} Failed] Unexpected Error: {e}")
                            self._log_failure_rows(
                                map_type, map_name, instance_id, scen_info, pending_algos,
                                "ERROR", f"Unexpected Error: {e}",
                            )
                            self._completed_tasks += 1
                            print(f"  {self._format_eta()}")

        self.generate_summary()

    def generate_summary(self) -> None:
        elapsed = time.perf_counter() - self._bench_start_time
        elapsed_td = datetime.timedelta(seconds=int(elapsed))
        print(f"\n========== GENERATING SUMMARY (Benchmark took {elapsed_td}) ==========")
        algo_names = [A.__name__ for A in self.algorithms]
        write_benchmark_summary(self.results, algo_names, self.summary_output_file)
        print(f"Summary generated successfully at: {self.summary_output_file}")
        print(f"Files saved to: {self.run_dir}/")


def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Run with the shell working directory set to the repository root so imports "
        "and relative paths (e.g. tests/...) resolve correctly.\n\n"
        "Examples:\n"
        "  python core/benchmark/resumable.py --list-file tests/scenario_lists/scenarios_warframe-room-random-maze-dao-City_min80_max220_5m_30s.csv "
        "--algorithms MxaStar,MxbaStar_TD --cores 4 --run-name my_run\n"
        "  python core/benchmark/resumable.py --list-file tests/scenario_lists/scenarios_random_min120_max250_5m_50s.csv "
        "--map-type random maze --algorithms MxbaMG --cores 4 --run-name my_run\n"
        "  python core/benchmark/resumable.py --resume --run-name my_run "
        "--list-file tests/scenario_lists/scenarios_random_min120_max250_5m_50s.csv "
        "--map-type random --algorithms MxbaMG\n"
        "  (Use the same --map-type arguments, or omit for all types, when resuming.)"
    )
    algo_help = "Comma-separated names: " + ", ".join(sorted(ALGORITHM_MAP))
    parser = argparse.ArgumentParser(
        description="Resumable list-mode pathfinding benchmarks.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--list-file",
        required=True,
        help="CSV path relative to repo root or absolute (map_file, start, goal columns).",
    )
    parser.add_argument(
        "--map-type",
        nargs="*",
        default=None,
        metavar="TYPE",
        help="Only queue scenarios under maps/<TYPE>/... "
             "(repeatable, e.g. --map-type random maze). "
             "Omit to run all types present in --list-file.",
    )
    parser.add_argument(
        "--algorithms",
        default="MxbaMG",
        metavar="NAMES",
        help=f"{algo_help} (default: %(default)s)",
    )
    parser.add_argument(
        "--cores",
        type=int,
        default=2,
        dest="num_cores",
        metavar="N",
        help="Worker processes (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        dest="timeout_seconds",
        metavar="SEC",
        help="Per-algorithm wall-clock cap in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--max-cost",
        type=float,
        default=250.0,
        dest="max_cost_allowed",
        metavar="COST",
        help="Skip scenarios whose optimal path cost exceeds this (default: %(default)s)",
    )
    parser.add_argument(
        "--run-name",
        default="",
        dest="run_name",
        help="Output folder under tests/benchmark_runs/; required with --resume",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help=(
            "Resume into tests/benchmark_runs/<run-name>/; skip completed CSV rows, "
            "but retry TIMEOUT scenarios."
        ),
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        algorithms = resolve_algorithm_names(args.algorithms)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.num_cores < 1:
        print("error: --cores must be >= 1", file=sys.stderr)
        return 2
    if args.timeout_seconds < 1:
        print("error: --timeout must be >= 1", file=sys.stderr)
        return 2
    if args.max_cost_allowed < 0:
        print("error: --max-cost must be >= 0", file=sys.stderr)
        return 2

    try:
        runner = ResumableListBenchmarkRunner(
            algorithms=algorithms,
            list_file=args.list_file,
            map_types=args.map_type,
            num_cores=args.num_cores,
            timeout_seconds=args.timeout_seconds,
            run_name=args.run_name,
            resume=args.resume,
            max_cost_allowed=args.max_cost_allowed,
        )
        runner.execute()
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
