import argparse
import os
import sys
import csv
import time
import datetime
from pebble import ProcessPool
from concurrent.futures import TimeoutError
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import combinations
from collections import defaultdict
from typing import List, Type, Dict, Any, Optional

# ==========================================
# BULLETPROOF PATH RESOLUTION (before any repo-root imports)
# ==========================================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from algorithms.MXA_Star.MxaStarLE import MxaStarLE

from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array
from core.scen_parser import ScenParser

# Algorithms
from algorithms.AStar import AStar
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MxaOE.MxaOE import MxaOE
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from algorithms.MXBAE_Star.MxbaeStar_MultiEval.MxbaeStar_MultiEval import MxbaeStar_MultiEval
from algorithms.MXBAE_Star.MxbaeStar_MultiEval.MxbaeStar_MultiEvalLE import MxbaeStar_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMG import MxbaeMG
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMGLE import MxbaeMGLE
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEval import MG_MultiEval
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEvalLE import MG_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIG import MxbaeDIG
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIGLE import MxbaeDIGLE
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEval import DIG_MultiEval
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEvalLE import DIG_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TD import MxbaeStar_TD
from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TDLE import MxbaeStar_TDLE
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEval import TD_MultiEval
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEvalLE import TD_MultiEvalLE
# Empirical baseline: avg seconds per algo-run (incl. baseline A*),
# derived from ~1,080 scenarios across multiple benchmark runs.
AVG_SECONDS_PER_ALGO_RUN = 30

# CLI: name -> class (used by --algorithms)
ALGORITHM_REGISTRY: Dict[str, Type[Any]] = {
    "AStar": AStar,
    "MxaStar": MxaStar,
    "MxaStarLE": MxaStarLE,
    "MxaOE": MxaOE,
    "MxbaeStar": MxbaeStar,
    "MxbaeStarLE": MxbaeStarLE,
    "MxbaeStar_MultiEval": MxbaeStar_MultiEval,
    "MxbaeStar_MultiEvalLE": MxbaeStar_MultiEvalLE,
    "MxbaeMG": MxbaeMG,
    "MxbaeMGLE": MxbaeMGLE,
    "MG_MultiEval": MG_MultiEval,
    "MG_MultiEvalLE": MG_MultiEvalLE,
    "MxbaeDIG": MxbaeDIG,
    "MxbaeDIGLE": MxbaeDIGLE,
    "DIG_MultiEval": DIG_MultiEval,
    "DIG_MultiEvalLE": DIG_MultiEvalLE,
    "MxbaeStar_TD": MxbaeStar_TD,
    "MxbaeStar_TDLE": MxbaeStar_TDLE,
    "TD_MultiEval": TD_MultiEval,
    "TD_MultiEvalLE": TD_MultiEvalLE,
}


def resolve_algorithm_names(names_csv: str) -> List[Type[Any]]:
    """Comma-separated registry keys (e.g. MxaStar,MxbaeMG)."""
    parts = [p.strip() for p in names_csv.split(",") if p.strip()]
    if not parts:
        raise ValueError("--algorithms must list at least one name.")
    out: List[Type[Any]] = []
    valid = ", ".join(sorted(ALGORITHM_REGISTRY))
    for name in parts:
        cls = ALGORITHM_REGISTRY.get(name)
        if cls is None:
            raise ValueError(f"Unknown algorithm {name!r}. Valid: {valid}")
        out.append(cls)
    return out


# ==========================================
# MULTIPROCESSING WORKER LOGIC
# ==========================================
_worker_map_cache = {}


def _get_worker_map(map_path: str, is_3d: bool):
    """Loads and caches the map, returning both the grid and dimensions."""
    if map_path not in _worker_map_cache:
        if is_3d:
            grid, dimensions = load_3d_vxl_to_1d_array(map_path)
            _worker_map_cache[map_path] = (grid, dimensions)
        else:
            grid = load_map_to_grid(map_path)
            # Standard 2D dimensions: (width, height)
            dimensions = (len(grid[0]) if grid else 0, len(grid))
            _worker_map_cache[map_path] = (grid, dimensions)

    return _worker_map_cache[map_path]

def _worker_baseline(grid_map: List, start_pos: tuple, goal_pos: tuple, dimensions: tuple, timeout_seconds: int) -> int:
    """Runs a headless A* search to find the true optimal cost (2D or 3D) with a timeout."""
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
            # Break if it found a path OR if it was instantly flagged as invalid
            if final_state and (final_state.get('path') or final_state.get('status') == 'INVALID_SCENARIO'):
                break
    except StopIteration as e:
        if e.value:
            final_state = e.value

    if final_state and final_state.get('cost') != -1:
        return final_state['cost']
    return -1


def worker_process_scenario(args: tuple) -> List[Dict[str, Any]]:
    map_path, map_type, map_name, scen, algorithms, timeout_seconds = args

    is_3d = scen.get('is_3d', False)
    grid_map, dimensions = _get_worker_map(map_path, is_3d)

    # Extract positions
    if is_3d:
        start_pos = (scen['start_col'], scen['start_row'], scen['start_z'])
        goal_pos = (scen['goal_col'], scen['goal_row'], scen['goal_z'])

        # --- NEW 3D WALL CHECK ---
        w, h, d = dimensions
        start_idx = start_pos[2] * (w * h) + start_pos[1] * w + start_pos[0]
        goal_idx = goal_pos[2] * (w * h) + goal_pos[1] * w + goal_pos[0]
        start_is_wall = grid_map[start_idx] != 0
        goal_is_wall = grid_map[goal_idx] != 0

    else:
        start_pos = (scen['start_row'], scen['start_col'])
        goal_pos = (scen['goal_row'], scen['goal_col'])

        # --- NEW 2D WALL CHECK ---
        start_cell = grid_map[start_pos[0]][start_pos[1]]
        goal_cell = grid_map[goal_pos[0]][goal_pos[1]]

        # Standard Moving AI unpassable characters and integer walls
        unpassable = ['@', 'O', 'T', 'W', 1]
        start_is_wall = start_cell in unpassable
        goal_is_wall = goal_cell in unpassable

    instance_id = scen['id']

    # --- ABORT IF START OR GOAL IS A WALL ---
    if start_is_wall or goal_is_wall:
        results = []
        start_str = "_".join(map(str, start_pos))
        goal_str = "_".join(map(str, goal_pos))

        # Instantly log the scenario as invalid for all algorithms and skip the search!
        for AlgoClass in algorithms:
            data = {
                'map_type': map_type, 'instance': instance_id, 'algorithm': AlgoClass.__name__,
                'map': map_name, 'start': start_str, 'goal': goal_str,
                'time': 0.0, 'cost': -1, 'status': "INVALID_SCENARIO",
                'Error_Note': "SKIPPED: Start or Goal is trapped inside a wall."
            }
            results.append(data)
        return results

    # --- NORMAL EXECUTION CONTINUES ---
    # Calculate True Baseline dynamically
    baseline_cost = _worker_baseline(grid_map, start_pos, goal_pos, dimensions, timeout_seconds)

    results = []

    for AlgoClass in algorithms:
        start_time = time.perf_counter()

        # ... (Keep the rest of your algorithm setup and try/except block) ...
        algo = AlgoClass(grid_map, start_pos, goal_pos, dimensions=dimensions)
        algo.visualize = False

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
                # Break if it found a path OR if it was instantly flagged as invalid
                if final_state and (final_state.get('path') or final_state.get('status') == 'INVALID_SCENARIO'):
                    break
        except StopIteration as e:
            if e.value:
                final_state = e.value

        elapsed_time = time.perf_counter() - start_time
        cost = final_state.get('cost', -1) if final_state else -1

        status = "SUCCESS"
        error_note = ""
        # 1.
        if final_state and final_state.get('status') == 'INVALID_SCENARIO':
            status = "INVALID_SCENARIO"
            error_note = "SKIPPED: Start or Goal is trapped inside a wall."
            cost = -1

        # 1. Handle Timeouts first
        if baseline_cost == -2:
            status = "TIMEOUT"
            error_note = f"SKIPPED: Baseline A* timed out ({timeout_seconds}s)."
            cost = -1
        elif timeout_triggered or cost == 'TIMEOUT':
            status = "TIMEOUT"
            error_note = f"SKIPPED: Algorithm timeout exceeded ({timeout_seconds}s)."
            cost = -1

        # 2. Handle Unreachable Scenarios (No Path Exists)
        elif baseline_cost == -1:
            if cost == -1:
                status = "SUCCESS"
                error_note = "Valid: Both baseline and algorithm correctly proved no path exists."
            else:
                status = "SUBOPTIMAL_ERROR"
                error_note = f"FATAL ERROR: Baseline proved unreachable, but algorithm hallucinated a path of cost {cost}!"

        # 3. Handle Normal Scenarios
        elif cost == -1:
            status = "SUBOPTIMAL_ERROR"
            error_note = f"ERROR: Algorithm failed to find a path, but true optimal cost is {baseline_cost}."
        elif cost != baseline_cost:
            status = "SUBOPTIMAL_ERROR"
            error_note = f"ERROR: Expected true A* cost {baseline_cost}, found {cost}."

        data = {
            'map_type': map_type,
            'instance': instance_id,
            'algorithm': AlgoClass.__name__,
            'map': map_name,
            'start': "_".join(map(str, start_pos)),  # Safe formatting for any tuple length
            'goal': "_".join(map(str, goal_pos)),  # Safe formatting for any tuple length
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
            'Error_Note': error_note
        }
        results.append(data)

    return results


# ==========================================
# MAIN BENCHMARK RUNNER
# ==========================================
class BenchmarkRunner:
    def __init__(
            self,
            algorithms: List[Type],
            map_types: List[str] = None,
            maps_per_type: int = 0,
            map_selection_mode: str = "sequential",
            list_file: str = "",
            scenario_step: int = 50,
            max_scenarios_per_map: int = None,
            min_cost_threshold: float = 0.0,
            num_cores: int = 2,
            timeout_seconds: int = 300,
            run_name: str = ""
    ):
        self.algorithms = algorithms
        self.map_types = map_types or []
        self.maps_per_type = maps_per_type
        self.map_selection_mode = map_selection_mode
        self.list_file = list_file
        self.scenario_step = scenario_step
        self.max_scenarios_per_map = max_scenarios_per_map
        self.min_cost_threshold = min_cost_threshold
        self.num_cores = num_cores
        self.timeout_seconds = timeout_seconds

        if self.map_selection_mode == "list" and not self.list_file:
            raise ValueError("list_file is required when map_selection_mode='list'")

        base_tests_dir = os.path.join(PROJECT_ROOT, "tests", "benchmark_runs")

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
        self._completed_tasks = 0
        self._total_tasks = 0
        self._init_csv()

    def _init_csv(self) -> None:
        headers = [
            'map_type', 'instance', 'algorithm', 'map', 'start', 'goal',
            'time', 'cost', 'start_h', 'generated', 'expanded',
            'expanded_forward', 'expanded_backward', 'walls_added', 'sensing',
            'lazy_switch', 'local_generated', 'local_expanded', 'local_walls',
            'direction_flip_count', 'optimal_cost_expected', 'status', 'Error_Note'
        ]
        with open(self.raw_output_file, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

    def _log_to_csv(self, data: Dict[str, Any]) -> None:
        headers = [
            'map_type', 'instance', 'algorithm', 'map', 'start', 'goal',
            'time', 'cost', 'start_h', 'generated', 'expanded',
            'expanded_forward', 'expanded_backward', 'walls_added', 'sensing',
            'lazy_switch', 'local_generated', 'local_expanded', 'local_walls',
            'direction_flip_count', 'optimal_cost_expected', 'status', 'Error_Note'
        ]
        row = [data.get(h, 0) for h in headers]
        with open(self.raw_output_file, mode='a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(row)

    def _discover_directories(self, map_type: str) -> tuple[str, str]:
        base_dir = os.path.join(PROJECT_ROOT, "maps", map_type)
        map_dir, scen_dir = None, None

        if os.path.exists(base_dir):
            for sub in os.listdir(base_dir):
                sub_path = os.path.join(base_dir, sub)
                if os.path.isdir(sub_path):
                    if "map" in sub.lower():
                        map_dir = sub_path
                    elif "scan" in sub.lower() or "scen" in sub.lower():
                        scen_dir = sub_path

        return map_dir, scen_dir

    def _print_time_estimate(self) -> None:
        total_maps = self.maps_per_type * len(self.map_types)
        scen_per_map = self.max_scenarios_per_map if self.max_scenarios_per_map else "?"
        num_algos = len(self.algorithms) + 1  # +1 for the baseline A*

        if isinstance(scen_per_map, int):
            total_tasks = total_maps * scen_per_map

            estimated_seconds = (total_tasks / max(self.num_cores, 1)) * AVG_SECONDS_PER_ALGO_RUN * num_algos
            estimated_td = datetime.timedelta(seconds=int(estimated_seconds))
            estimated_eta = datetime.datetime.now() + datetime.timedelta(seconds=int(estimated_seconds))

            print(f"--- Time Estimate ---")
            print(f"    Map types: {len(self.map_types)} | Maps/type: {self.maps_per_type} | "
                  f"Max scenarios/map: {scen_per_map} | Algorithms: {num_algos} (incl. baseline)")
            print(f"    Total tasks: {total_tasks} | Timeout/algo: {self.timeout_seconds}s | Cores: {self.num_cores}")
            print(f"    Estimated duration: {estimated_td}  (avg {AVG_SECONDS_PER_ALGO_RUN}s/algo-run)")
            print(f"    Estimated finish by: ~{estimated_eta.strftime('%H:%M:%S')}")
        else:
            print(f"--- Time Estimate ---")
            print(f"    Map types: {len(self.map_types)} | Maps/type: {self.maps_per_type} | "
                  f"max_scenarios_per_map not set — cannot estimate total duration.")
        print()

    def _format_eta(self) -> str:
        if self._completed_tasks == 0 or self._total_tasks == 0:
            return ""
        return f"[{self._completed_tasks}/{self._total_tasks} completed]"

    def _parse_list_file(self) -> List[Dict[str, Any]]:
        """Reads the CSV list file and returns a list of scenario dicts."""
        list_path = os.path.join(PROJECT_ROOT, self.list_file) if not os.path.isabs(self.list_file) else self.list_file

        if not os.path.exists(list_path):
            raise FileNotFoundError(f"List file not found: {list_path}")

        entries = []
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
                        'optimal_cost': 0,
                    }
                else:
                    scen = {
                        'id': row_num,
                        'is_3d': False,
                        'start_row': int(start_parts[0]),
                        'start_col': int(start_parts[1]),
                        'goal_row': int(goal_parts[0]),
                        'goal_col': int(goal_parts[1]),
                        'optimal_cost': 0,
                    }

                path_parts = map_file.replace('\\', '/').split('/')
                map_type = path_parts[1] if len(path_parts) > 1 else "unknown"
                map_name = os.path.basename(map_file)
                map_path = os.path.join(PROJECT_ROOT, map_file) if not os.path.isabs(map_file) else map_file

                entries.append({
                    'map_path': map_path,
                    'map_type': map_type,
                    'map_name': map_name,
                    'scen': scen,
                })

        return entries

    def _execute_from_list(self) -> None:
        """Runs benchmark scenarios from a user-provided CSV list file."""
        print(f"========== STARTING LIST-MODE BENCHMARK (Cores: {self.num_cores}) ==========")
        print(f"    List file: {self.list_file}")
        self._bench_start_time = time.perf_counter()

        entries = self._parse_list_file()
        self._total_tasks = len(entries)
        self._completed_tasks = 0
        print(f"    Loaded {self._total_tasks} scenario(s) from list file.\n")

        groups = defaultdict(list)
        for entry in entries:
            groups[entry['map_path']].append(entry)

        for map_path, group in groups.items():
            map_type = group[0]['map_type']
            map_name = group[0]['map_name']
            print(f"\n>> Map Type: {map_type} | Map: {map_name} | Queued Tasks: {len(group)}")

            tasks = [
                (e['map_path'], e['map_type'], e['map_name'], e['scen'], self.algorithms, self.timeout_seconds)
                for e in group
            ]

            with ProcessPool(max_workers=self.num_cores) as pool:
                futures = {}
                for task in tasks:
                    future = pool.schedule(
                        worker_process_scenario, args=[task], timeout=self.timeout_seconds + 2
                    )
                    futures[future] = task

                for future in as_completed(futures):
                    task = futures[future]
                    scen_info = task[3]
                    instance_id = scen_info['id']

                    try:
                        scenario_results = future.result()
                        print(f"  [Scen {instance_id:>4} Done]  ", end="")

                        for data in scenario_results:
                            self._log_to_csv(data)
                            self.results[data['map_type']][f"{data['map']}_{data['instance']}"][
                                data['algorithm']] = data
                            algo_str = f"{data['algorithm']}: {data['status']}"
                            print(f"{algo_str:<25} ({data['time']:>5.2f}s) | ", end="")
                        self._completed_tasks += 1
                        print(self._format_eta())

                    except TimeoutError:
                        print(
                            f"  [Scen {instance_id:>4} Failed] HARD TIMEOUT TRIGGERED (OS Killed at {self.timeout_seconds}s)")
                        scen = task[3]
                        is_3d = scen.get('is_3d', False)
                        if is_3d:
                            start_str = f"{scen['start_col']}_{scen['start_row']}_{scen['start_z']}"
                            goal_str = f"{scen['goal_col']}_{scen['goal_row']}_{scen['goal_z']}"
                        else:
                            start_str = f"{scen['start_col']}_{scen['start_row']}"
                            goal_str = f"{scen['goal_col']}_{scen['goal_row']}"
                        for AlgoClass in self.algorithms:
                            data = {
                                'map_type': map_type, 'instance': instance_id, 'algorithm': AlgoClass.__name__,
                                'map': map_name, 'start': start_str, 'goal': goal_str,
                                'time': self.timeout_seconds, 'cost': -1, 'status': "TIMEOUT",
                                'Error_Note': "SKIPPED: Hard OS Timeout"
                            }
                            self._log_to_csv(data)
                            self.results[map_type][f"{map_name}_{instance_id}"][AlgoClass.__name__] = data
                        self._completed_tasks += 1
                        print(f"  {self._format_eta()}")
                    except Exception as e:
                        self._completed_tasks += 1
                        print(f"  [Scen {instance_id:>4} Failed] Unexpected Error: {e}")

        self.generate_summary()

    def execute(self) -> None:
        if self.map_selection_mode == "list":
            self._execute_from_list()
            return

        print(f"========== STARTING MULTIPROCESSING BENCHMARK (Cores: {self.num_cores}) ==========")
        self._completed_tasks = 0
        self._total_tasks = 0
        self._print_time_estimate()

        # Pre-scan: collect all map work items to know the true total upfront
        all_map_work = []
        for map_type in self.map_types:
            map_dir, scen_dir = self._discover_directories(map_type)
            if not map_dir or not scen_dir:
                print(f"[!] Could not find directories for map_type '{map_type}'. Skipping.")
                continue

            available_maps = sorted(
                [f for f in os.listdir(map_dir) if f.endswith('.map') or f.endswith('.vxl') or f.endswith('.3dmap')])

            if not available_maps:
                print(f"[!] WARNING: Found 0 valid map files (.map, .vxl, .3dmap) in directory:\n    -> {map_dir}")
                continue

            import random
            if self.map_selection_mode == "random": random.shuffle(available_maps)
            selected_maps = available_maps[:self.maps_per_type]

            for map_file in selected_maps:
                map_path = os.path.join(map_dir, map_file)

                possible_scen_names = [
                    map_file + ".scen",
                    map_file + ".3dscen",
                    map_file.replace(".3dmap", ".3dscen")
                ]

                scen_path = None
                for name in possible_scen_names:
                    temp_path = os.path.join(scen_dir, name)
                    if os.path.exists(temp_path):
                        scen_path = temp_path
                        break

                if not scen_path:
                    print(f"[!] WARNING: Skipping map '{map_file}'. Could not find scenario file in {scen_dir}")
                    print(f"    -> Looked for: {possible_scen_names}")
                    continue

                scenarios = ScenParser.parse(scen_path)
                scenarios = [s for s in scenarios if s['optimal_cost'] >= self.min_cost_threshold]

                sampled_scenarios = scenarios[::self.scenario_step]
                if self.max_scenarios_per_map is not None:
                    sampled_scenarios = sampled_scenarios[:self.max_scenarios_per_map]

                if not sampled_scenarios:
                    print(
                        f"\n>> Map Type: {map_type} | Map: {map_file} | 0 Scenarios met threshold (min cost: {self.min_cost_threshold}).")
                    continue

                all_map_work.append((map_path, map_type, map_file, sampled_scenarios))
                self._total_tasks += len(sampled_scenarios)

        print(f"\n    Total scenarios across all maps: {self._total_tasks}")
        self._bench_start_time = time.perf_counter()

        for map_path, map_type, map_file, sampled_scenarios in all_map_work:
            print(f"\n>> Map Type: {map_type} | Map: {map_file} | Queued Tasks: {len(sampled_scenarios)}")

            tasks = [(map_path, map_type, map_file, scen, self.algorithms, self.timeout_seconds) for scen in
                     sampled_scenarios]

            with ProcessPool(max_workers=self.num_cores) as pool:
                futures = {}
                for task in tasks:
                    future = pool.schedule(worker_process_scenario, args=[task], timeout=self.timeout_seconds + 2)
                    futures[future] = task

                for future in as_completed(futures):
                    task = futures[future]
                    scen_info = task[3]
                    instance_id = scen_info['id']
                    map_type = task[1]
                    map_name = task[2]

                    try:
                        scenario_results = future.result()
                        print(f"  [Scen {instance_id:>4} Done]  ", end="")

                        for data in scenario_results:
                            self._log_to_csv(data)
                            self.results[data['map_type']][f"{data['map']}_{data['instance']}"][
                                data['algorithm']] = data
                            algo_str = f"{data['algorithm']}: {data['status']}"
                            print(f"{algo_str:<25} ({data['time']:>5.2f}s) | ", end="")
                        self._completed_tasks += 1
                        print(self._format_eta())

                    except TimeoutError:
                        print(
                            f"  [Scen {instance_id:>4} Failed] HARD TIMEOUT TRIGGERED (OS Killed at {self.timeout_seconds}s)")
                        scen = task[3]
                        is_3d = scen.get('is_3d', False)
                        if is_3d:
                            start_str = f"{scen['start_col']}_{scen['start_row']}_{scen['start_z']}"
                            goal_str = f"{scen['goal_col']}_{scen['goal_row']}_{scen['goal_z']}"
                        else:
                            start_str = f"{scen['start_col']}_{scen['start_row']}"
                            goal_str = f"{scen['goal_col']}_{scen['goal_row']}"
                        for AlgoClass in self.algorithms:
                            data = {
                                'map_type': map_type, 'instance': instance_id, 'algorithm': AlgoClass.__name__,
                                'map': map_name, 'start': start_str, 'goal': goal_str,
                                'time': self.timeout_seconds, 'cost': -1, 'status': "TIMEOUT",
                                'Error_Note': "SKIPPED: Hard OS Timeout"
                            }
                            self._log_to_csv(data)
                            self.results[map_type][f"{map_name}_{instance_id}"][AlgoClass.__name__] = data
                        self._completed_tasks += 1
                        print(f"  {self._format_eta()}")
                    except Exception as e:
                        self._completed_tasks += 1
                        print(f"  [Scen {instance_id:>4} Failed] Unexpected Error: {e}")
        self.generate_summary()
    def generate_summary(self) -> None:
        elapsed = time.perf_counter() - self._bench_start_time
        elapsed_td = datetime.timedelta(seconds=int(elapsed))
        print(f"\n========== GENERATING SUMMARY (Benchmark took {elapsed_td}) ==========")
        with open(self.summary_output_file, 'w') as f:
            for map_type, scenarios_dict in self.results.items():
                total_scenarios = len(scenarios_dict)
                algo_names = [A.__name__ for A in self.algorithms]
                if total_scenarios == 0: continue

                f.write(f"{'=' * 100}\n")
                f.write(f"Map Type: {map_type.upper()} | Total Scenarios Sampled: {total_scenarios}\n")
                f.write(f"{'=' * 100}\n")

                pairs = list(combinations(algo_names, 2))
                for algo_a, algo_b in pairs:
                    valid_runs, a_sense_wins, b_sense_wins, sense_ties = 0, 0, 0, 0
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
                                    if val_b > 0: stats[m]['a_margins'].append(((val_b - val_a) / val_b) * 100)
                                elif val_b < val_a:
                                    stats[m]['b_wins'] += 1
                                    if val_a > 0: stats[m]['b_margins'].append(((val_a - val_b) / val_a) * 100)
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
                            a_margin_avg = sum(stats[m]['a_margins']) / len(stats[m]['a_margins']) if stats[m][
                                'a_margins'] else 0
                            b_margin_avg = sum(stats[m]['b_margins']) / len(stats[m]['b_margins']) if stats[m][
                                'b_margins'] else 0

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
                        f.write(f"(No common successful runs to compare)\n")
                    f.write("\n")

                f.write(f"{'-' * 100}\n")
                f.write(
                    f"Algorithm Status Tally ({map_type.capitalize()} - {total_scenarios} Total Scenarios Sampled):\n")

                for name in algo_names:
                    succeeded = sum(
                        1 for scen in scenarios_dict.values() if scen.get(name, {}).get('status') == 'SUCCESS')
                    timeouts = sum(
                        1 for scen in scenarios_dict.values() if scen.get(name, {}).get('status') == 'TIMEOUT')
                    subopts = sum(
                        1 for scen in scenarios_dict.values() if scen.get(name, {}).get('status') == 'SUBOPTIMAL_ERROR')
                    f.write(
                        f" * {name:<10}: {succeeded:>3} Succeeded | {timeouts:>2} Timeouts | {subopts:>2} Suboptimal\n")
                f.write(f"{'=' * 100}\n\n")

        print(f"Summary generated successfully at: {self.summary_output_file}")
        print(f"Files saved to: {self.run_dir}/")


def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Run with the shell working directory set to the repository root so imports "
        "and relative paths (e.g. tests/...) resolve correctly.\n\n"
        "Examples:\n"
        "  python core/benchmark.py list --list-file tests/my_scenarios.csv --algorithms MxbaeMG\n"
        "  python core/benchmark.py discover --map-types random --maps-per-type 2 --order random "
        "--algorithms MxbaeMG,MxaStar --scenario-step 10 --max-scenarios-per-map 5"
    )
    parser = argparse.ArgumentParser(
        description="Multiprocess pathfinding benchmarks (BenchmarkRunner).",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    common = argparse.ArgumentParser(add_help=False)
    algo_help = "Comma-separated names: " + ", ".join(sorted(ALGORITHM_REGISTRY))
    common.add_argument(
        "--algorithms",
        default="MxbaeMG",
        metavar="NAMES",
        help=f"{algo_help} (default: %(default)s)",
    )
    common.add_argument(
        "--cores",
        type=int,
        default=2,
        dest="num_cores",
        metavar="N",
        help="Worker processes (default: %(default)s)",
    )
    common.add_argument(
        "--timeout",
        type=int,
        default=300,
        dest="timeout_seconds",
        metavar="SEC",
        help="Per-algorithm wall-clock cap in seconds (default: %(default)s)",
    )
    common.add_argument(
        "--run-name",
        default="",
        dest="run_name",
        help="Output folder under tests/benchmark_runs/; omit or empty for timestamp-based name (default: empty)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser(
        "list",
        parents=[common],
        help="Run scenarios from a CSV (map_file, start, goal columns).",
    )
    p_list.add_argument(
        "--list-file",
        required=True,
        help="CSV path relative to repo root or absolute.",
    )

    p_disc = sub.add_parser(
        "discover",
        parents=[common],
        help="Scan maps/<type>/ for .map/.3dmap and matching .scen files.",
    )
    p_disc.add_argument(
        "--map-types",
        nargs="+",
        required=True,
        metavar="TYPE",
        help="Subfolders under maps/, e.g. random dao maze room",
    )
    p_disc.add_argument(
        "--maps-per-type",
        type=int,
        required=True,
        metavar="N",
        help="Number of map files to use per map type.",
    )
    p_disc.add_argument(
        "--order",
        choices=("sequential", "random"),
        required=True,
        help="Order for selecting map files within each type.",
    )
    p_disc.add_argument(
        "--scenario-step",
        type=int,
        default=50,
        help="Use every Nth scenario from each scenario file (default: %(default)s)",
    )
    p_disc.add_argument(
        "--max-scenarios-per-map",
        type=int,
        default=None,
        metavar="N",
        help="Optional cap after stepping (default: no cap)",
    )
    p_disc.add_argument(
        "--min-cost-threshold",
        type=float,
        default=0.0,
        metavar="COST",
        help="Skip scenarios with optimal cost below this (default: %(default)s)",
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

    try:
        if args.command == "list":
            runner = BenchmarkRunner(
                algorithms=algorithms,
                map_types=[],
                maps_per_type=0,
                map_selection_mode="list",
                list_file=args.list_file,
                scenario_step=50,
                max_scenarios_per_map=None,
                min_cost_threshold=0.0,
                num_cores=args.num_cores,
                timeout_seconds=args.timeout_seconds,
                run_name=args.run_name,
            )
        elif args.command == "discover":
            if args.maps_per_type < 1:
                print("error: --maps-per-type must be >= 1", file=sys.stderr)
                return 2
            runner = BenchmarkRunner(
                algorithms=algorithms,
                map_types=args.map_types,
                maps_per_type=args.maps_per_type,
                map_selection_mode=args.order,
                list_file="",
                scenario_step=args.scenario_step,
                max_scenarios_per_map=args.max_scenarios_per_map,
                min_cost_threshold=args.min_cost_threshold,
                num_cores=args.num_cores,
                timeout_seconds=args.timeout_seconds,
                run_name=args.run_name,
            )
        else:
            print(f"error: unknown command {args.command!r}", file=sys.stderr)
            return 2

        runner.execute()
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130

    return 0


# Examples (programmatic):
#   BenchmarkRunner(algorithms=[MxbaeMG], map_selection_mode="list", list_file="tests/my_scenarios.csv", ...)
if __name__ == "__main__":
    raise SystemExit(main())