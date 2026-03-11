import os
import sys
import csv
import time
import datetime
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import combinations
from collections import defaultdict
from typing import List, Type, Dict, Any

# ==========================================
# BULLETPROOF PATH RESOLUTION
# ==========================================
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid
from core.scen_parser import ScenParser
from algorithms.AStar import AStar

# ==========================================
# MULTIPROCESSING WORKER LOGIC
# ==========================================
_worker_map_cache = {}


def _get_worker_map(map_path: str) -> List[List[int]]:
    if map_path not in _worker_map_cache:
        _worker_map_cache[map_path] = load_map_to_grid(map_path)
    return _worker_map_cache[map_path]


def _worker_baseline(grid_map: List[List[int]], start_pos: tuple, goal_pos: tuple) -> int:
    algo = AStar(grid_map, start_pos, goal_pos)
    algo.visualize = False
    vs, vg = Node(start_pos), Node(goal_pos)
    generator = algo.search(vs, vg)

    final_state = None
    try:
        while True:
            final_state = next(generator)
            if final_state and final_state.get('path'):
                break
    except StopIteration as e:
        if e.value:
            final_state = e.value

    if final_state and final_state.get('cost') != -1:
        return final_state['cost']
    return -1


def worker_process_scenario(args: tuple) -> List[Dict[str, Any]]:
    map_path, map_type, map_name, scen, algorithms, timeout_seconds = args
    grid_map = _get_worker_map(map_path)

    start_pos = (scen['start_row'], scen['start_col'])
    goal_pos = (scen['goal_row'], scen['goal_col'])
    instance_id = scen['id']

    baseline_cost = _worker_baseline(grid_map, start_pos, goal_pos)
    results = []

    for AlgoClass in algorithms:
        start_time = time.perf_counter()
        algo = AlgoClass(grid_map, start_pos, goal_pos)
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
                if final_state and final_state.get('path'):
                    break
        except StopIteration as e:
            if e.value:
                final_state = e.value

        elapsed_time = time.perf_counter() - start_time
        cost = final_state.get('cost', -1) if final_state else -1

        status = "SUCCESS"
        error_note = ""

        if timeout_triggered or cost == 'TIMEOUT':
            status = "TIMEOUT"
            error_note = f"SKIPPED: Timeout exceeded ({timeout_seconds}s)."
            cost = -1
        elif baseline_cost == -1:
            status = "SUBOPTIMAL_ERROR"
            error_note = "ERROR: Baseline A* found no valid path."
        elif cost != baseline_cost:
            status = "SUBOPTIMAL_ERROR"
            error_note = f"ERROR: Expected true A* cost {baseline_cost}, found {cost}."

        data = {
            'map_type': map_type,
            'instance': instance_id,
            'algorithm': AlgoClass.__name__,
            'map': map_name,
            'start': f"{start_pos[0]}_{start_pos[1]}",
            'goal': f"{goal_pos[0]}_{goal_pos[1]}",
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
            map_types: List[str],
            maps_per_type: int,
            map_selection_mode: str = "sequential",
            scenario_step: int = 50,
            max_scenarios_per_map: int = None,
            min_cost_threshold: float = 0.0,
            num_cores: int = 2,
            timeout_seconds: int = 300,
            run_name: str = ""  # <--- DIRECT ARGUMENT ADDED HERE
    ):
        self.algorithms = algorithms
        self.map_types = map_types
        self.maps_per_type = maps_per_type
        self.map_selection_mode = map_selection_mode
        self.scenario_step = scenario_step
        self.max_scenarios_per_map = max_scenarios_per_map
        self.min_cost_threshold = min_cost_threshold
        self.num_cores = num_cores
        self.timeout_seconds = timeout_seconds

        # --- Directory Routing Logic Inside the Class ---
        base_tests_dir = os.path.join(PROJECT_ROOT, "tests")

        # Default to timestamp if no run_name is provided
        if not run_name:
            folder_name = "run_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        else:
            folder_name = run_name

        self.run_dir = os.path.join(base_tests_dir, folder_name)

        # Safety Check: Prevent overwriting
        if os.path.exists(self.run_dir):
            self.run_dir += "_" + datetime.datetime.now().strftime("%H%M%S")

        os.makedirs(self.run_dir, exist_ok=True)

        self.raw_output_file = os.path.join(self.run_dir, "benchmark_raw.csv")
        self.summary_output_file = os.path.join(self.run_dir, "benchmark_summary.txt")
        # ------------------------------------------------

        self.results: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))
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

    def execute(self) -> None:
        print(f"========== STARTING MULTIPROCESSING BENCHMARK (Cores: {self.num_cores}) ==========")

        for map_type in self.map_types:
            map_dir, scen_dir = self._discover_directories(map_type)
            if not map_dir or not scen_dir:
                print(f"[!] Could not find directories for map_type '{map_type}'. Skipping.")
                continue

            available_maps = sorted([f for f in os.listdir(map_dir) if f.endswith('.map')])
            import random
            if self.map_selection_mode == "random": random.shuffle(available_maps)
            selected_maps = available_maps[:self.maps_per_type]

            for map_file in selected_maps:
                scen_file = map_file + ".scen"
                map_path = os.path.join(map_dir, map_file)
                scen_path = os.path.join(scen_dir, scen_file)

                if not os.path.exists(scen_path): continue

                scenarios = ScenParser.parse(scen_path)
                scenarios = [s for s in scenarios if s['optimal_cost'] >= self.min_cost_threshold]

                sampled_scenarios = scenarios[::self.scenario_step]
                if self.max_scenarios_per_map is not None:
                    sampled_scenarios = sampled_scenarios[:self.max_scenarios_per_map]

                if not sampled_scenarios:
                    print(f"\n>> Map Type: {map_type} | Map: {map_file} | 0 Scenarios met threshold.")
                    continue

                print(f"\n>> Map Type: {map_type} | Map: {map_file} | Queued Tasks: {len(sampled_scenarios)}")

                tasks = [(map_path, map_type, map_file, scen, self.algorithms, self.timeout_seconds) for scen in
                         sampled_scenarios]

                with ProcessPoolExecutor(max_workers=self.num_cores) as executor:
                    futures = [executor.submit(worker_process_scenario, task) for task in tasks]

                    for future in as_completed(futures):
                        scenario_results = future.result()
                        instance_id = scenario_results[0]['instance']
                        print(f"  [Scen {instance_id:>4} Done]  ", end="")

                        for data in scenario_results:
                            self._log_to_csv(data)
                            self.results[data['map_type']][f"{data['map']}_{data['instance']}"][
                                data['algorithm']] = data

                            algo_str = f"{data['algorithm']}: {data['status']}"
                            print(f"{algo_str:<25} ({data['time']:>5.2f}s) | ", end="")
                        print()

        self.generate_summary()

    def generate_summary(self) -> None:
        print(f"\n========== GENERATING SUMMARY ==========")
        with open(self.summary_output_file, 'w') as f:
            for map_type, scenarios_dict in self.results.items():
                total_scenarios = len(scenarios_dict)
                algo_names = [A.__name__ for A in self.algorithms]
                if total_scenarios == 0: continue

                f.write(f"================================================================================\n")
                f.write(f"Map Type: {map_type.upper()} | Total Scenarios Sampled: {total_scenarios}\n")
                f.write(f"================================================================================\n")

                pairs = list(combinations(algo_names, 2))
                for algo_a, algo_b in pairs:
                    valid_runs, a_sense_wins, b_sense_wins, sense_ties = 0, 0, 0, 0
                    metrics = ['sensing', 'generated', 'expanded']
                    stats = {m: {'a_wins': 0, 'b_wins': 0, 'ties': 0, 'a_margins': [], 'b_margins': []} for m in
                             metrics}

                    for scen_data in scenarios_dict.values():
                        data_a = scen_data.get(algo_a)
                        data_b = scen_data.get(algo_b)

                        if data_a and data_b and data_a['status'] == 'SUCCESS' and data_b['status'] == 'SUCCESS':
                            valid_runs += 1
                            for m in metrics:
                                val_a = data_a[m]
                                val_b = data_b[m]
                                if val_a < val_b:
                                    stats[m]['a_wins'] += 1
                                    if val_b > 0: stats[m]['a_margins'].append(((val_b - val_a) / val_b) * 100)
                                elif val_b < val_a:
                                    stats[m]['b_wins'] += 1
                                    if val_a > 0: stats[m]['b_margins'].append(((val_a - val_b) / val_a) * 100)
                                else:
                                    stats[m]['ties'] += 1

                    f.write(f"Pair: {algo_a} (A) vs {algo_b} (B) | Shared Valid Runs: {valid_runs}\n")
                    f.write(f"--------------------------------------------------------------------------------\n")
                    f.write(
                        f"{'Metric':<12} | {'A Wins':<6} | {'B Wins':<6} | {'Ties':<4} | {'A Avg Margin (%)':<16} | {'B Avg Margin (%)':<16}\n")
                    f.write(f"--------------------------------------------------------------------------------\n")

                    if valid_runs > 0:
                        for m in metrics:
                            a_wins, b_wins, ties = stats[m]['a_wins'], stats[m]['b_wins'], stats[m]['ties']
                            a_margin_avg = sum(stats[m]['a_margins']) / len(stats[m]['a_margins']) if stats[m][
                                'a_margins'] else 0
                            b_margin_avg = sum(stats[m]['b_margins']) / len(stats[m]['b_margins']) if stats[m][
                                'b_margins'] else 0

                            a_margin_str = f"saved {a_margin_avg:>4.1f}%" if a_wins > 0 else "-"
                            b_margin_str = f"saved {b_margin_avg:>4.1f}%" if b_wins > 0 else "-"
                            f.write(
                                f"{m.capitalize():<12} | {a_wins:<6} | {b_wins:<6} | {ties:<4} | {a_margin_str:<16} | {b_margin_str:<16}\n")
                    else:
                        f.write(f"(No common successful runs to compare)\n")
                    f.write("\n")

                f.write(f"--------------------------------------------------------------------------------\n")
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
                f.write(f"================================================================================\n\n")

        print(f"Summary generated successfully at: {self.summary_output_file}")
        print(f"Files saved to: {self.run_dir}/")


if __name__ == "__main__":
    from algorithms.AStar import AStar
    from algorithms.MxaStar import MxaStar
    from algorithms.MxbaeStar import MxbaeStar

    # You can easily change this string, or leave it as "" to default to the time!
    MY_RUN_NAME = ""

    runner = BenchmarkRunner(
        algorithms=[MxaStar, MxbaeStar],
        map_types=["random", "room"],
        maps_per_type=2,
        map_selection_mode="random",
        scenario_step=50,
        max_scenarios_per_map=4,
        min_cost_threshold=150,
        num_cores=4,
        timeout_seconds=300,
        run_name=MY_RUN_NAME
    )

    runner.execute()