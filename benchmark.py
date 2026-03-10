import os
import csv
import time
import math
from itertools import combinations
from collections import defaultdict
from typing import List, Type, Dict, Any

# Internal imports based on your project architecture
from core.data_structures.Node import Node
from core.map_loader import load_map_to_grid
from core.scen_parser import ScenParser


class BenchmarkRunner:
    """
    Executes a rigorous benchmark testing suite for heuristic pathfinding algorithms.
    Produces both a raw CSV of all runs and a comparative summary text file.
    """

    def __init__(
            self,
            algorithms: List[Type],
            map_types: List[str],
            maps_per_type: int,
            map_selection_mode: str = "sequential",
            scenario_step: int = 50,
            max_scenarios_per_map: int = None,  # NEW: Default to None (no maximum)
            timeout_seconds: int = 300,
            raw_output_file: str = "benchmark_raw.csv",
            summary_output_file: str = "benchmark_summary.txt"
    ):
        self.algorithms = algorithms
        self.map_types = map_types
        self.maps_per_type = maps_per_type
        self.map_selection_mode = map_selection_mode
        self.scenario_step = scenario_step
        self.max_scenarios_per_map = max_scenarios_per_map
        self.timeout_seconds = timeout_seconds
        self.raw_output_file = raw_output_file
        self.summary_output_file = summary_output_file

        # Data store for generating the summary file later
        # Format: self.results[map_type][global_scenario_id][algo_name] = stats_dict
        self.results: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))

        self._init_csv()

    def _init_csv(self) -> None:
        """Initializes the raw CSV file with the required headers."""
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
        """Appends a single algorithm run to the raw CSV file."""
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
        """Dynamically finds the map and scen directories for a given category."""
        base_dir = os.path.join("maps", map_type)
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

    def run_single(self, map_type: str, scen: Dict[str, Any], map_name: str, grid_map: List[List[int]],
                   AlgorithmClass: Type) -> None:
        """Executes a single algorithm instance and records its performance."""
        algo_name = AlgorithmClass.__name__
        start_pos = (scen['start_row'], scen['start_col'])
        goal_pos = (scen['goal_row'], scen['goal_col'])
        optimal_cost = scen['optimal_cost']
        instance_id = scen['id']

        print(f"  -> Running {algo_name}...", end="", flush=True)

        algo = AlgorithmClass(grid_map, start_pos, goal_pos)
        algo.visualize = False

        vs, vg = Node(start_pos), Node(goal_pos)
        start_time = time.perf_counter()
        generator = algo.search(vs, vg)
        final_state = None
        timeout_triggered = False

        try:
            while True:
                if time.perf_counter() - start_time > self.timeout_seconds:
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

        # Validation Logic
        status = "SUCCESS"
        error_note = ""

        if timeout_triggered or cost == 'TIMEOUT':
            status = "TIMEOUT"
            error_note = f"SKIPPED: Timeout exceeded ({self.timeout_seconds}s)."
            cost = -1
        else:
            try:
                # Using 0.01 tolerance for natural numbers as per requirements
                if abs(float(cost) - float(optimal_cost)) > 0.01:
                    status = "SUBOPTIMAL_ERROR"
                    error_note = f"ERROR: Expected cost {optimal_cost}, found cost {cost}."
            except ValueError:
                status = "SUBOPTIMAL_ERROR"
                error_note = f"ERROR: Unrecognized cost format: {cost}"

        data = {
            'map_type': map_type,
            'instance': instance_id,
            'algorithm': algo_name,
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
            'optimal_cost_expected': optimal_cost,
            'status': status,
            'Error_Note': error_note
        }

        self._log_to_csv(data)

        # Save to memory for the summary generator
        global_scen_id = f"{map_name}_{instance_id}"
        self.results[map_type][global_scen_id][algo_name] = data

        print(f" [{status}] Time: {elapsed_time:.3f}s")

    def execute(self) -> None:
        """Main execution loop for all map types, maps, and algorithms."""
        print(f"========== STARTING BENCHMARK ==========")
        for map_type in self.map_types:
            map_dir, scen_dir = self._discover_directories(map_type)
            if not map_dir or not scen_dir:
                print(f"[!] Could not find directories for map_type '{map_type}'. Skipping.")
                continue

            # Gather maps and sort to ensure deterministic sequential picking
            available_maps = sorted([f for f in os.listdir(map_dir) if f.endswith('.map')])

            import random
            if self.map_selection_mode == "random":
                random.shuffle(available_maps)

            selected_maps = available_maps[:self.maps_per_type]

            for map_file in selected_maps:
                scen_file = map_file + ".scen"
                map_path = os.path.join(map_dir, map_file)
                scen_path = os.path.join(scen_dir, scen_file)

                if not os.path.exists(scen_path):
                    print(f"[*] Scenario file missing for {map_file}. Skipping.")
                    continue

                grid_map = load_map_to_grid(map_path)
                scenarios = ScenParser.parse(scen_path)

                # 1. Apply step sampling
                sampled_scenarios = scenarios[::self.scenario_step]

                # 2. Apply max scenarios limit (NEW LOGIC)
                if self.max_scenarios_per_map is not None:
                    sampled_scenarios = sampled_scenarios[:self.max_scenarios_per_map]

                print(
                    f"\n>> Map Type: {map_type} | Map: {map_file} | Total Scenarios Sampled: {len(sampled_scenarios)}")

                for scen in sampled_scenarios:
                    print(
                        f"\n[Scen {scen['id']}] Start: ({scen['start_row']}, {scen['start_col']}) | Goal: ({scen['goal_row']}, {scen['goal_col']})")
                    for AlgoClass in self.algorithms:
                        self.run_single(map_type, scen, map_file, grid_map, AlgoClass)

        self.generate_summary()

    def generate_summary(self) -> None:
        """Compiles the tracked benchmark statistics into a human-readable text file."""
        print(f"\n========== GENERATING SUMMARY ==========")

        with open(self.summary_output_file, 'w') as f:
            f.write("====================================================\n")
            f.write("               BENCHMARK SUMMARY REPORT             \n")
            f.write("====================================================\n\n")

            for map_type, scenarios_dict in self.results.items():
                f.write(f"#####################################\n")
                f.write(f" Map Type Category: {map_type.upper()}\n")
                f.write(f"#####################################\n")

                total_scenarios = len(scenarios_dict)
                f.write(f"Total Scenarios Run: {total_scenarios}\n\n")

                # 1. Tally Timeouts and Failures
                f.write("--- Algorithm Failure Counts ---\n")
                algo_names = [A.__name__ for A in self.algorithms]
                for name in algo_names:
                    timeouts = sum(
                        1 for scen in scenarios_dict.values() if scen.get(name, {}).get('status') == 'TIMEOUT')
                    subopts = sum(
                        1 for scen in scenarios_dict.values() if scen.get(name, {}).get('status') == 'SUBOPTIMAL_ERROR')
                    f.write(f" * {name}: {timeouts} Timeouts, {subopts} Suboptimal Errors\n")

                f.write("\n")

                # 2. Pairwise Matrix Comparisons
                f.write("--- Pairwise Head-to-Head (Valid Shared Runs Only) ---\n\n")
                pairs = list(combinations(algo_names, 2))

                for algo_a, algo_b in pairs:
                    valid_runs = 0
                    a_sense_wins, b_sense_wins, sense_ties = 0, 0, 0
                    a_time_wins, b_time_wins, time_ties = 0, 0, 0

                    for scen_data in scenarios_dict.values():
                        data_a = scen_data.get(algo_a)
                        data_b = scen_data.get(algo_b)

                        # Only compare if BOTH algorithms succeeded
                        if data_a and data_b and data_a['status'] == 'SUCCESS' and data_b['status'] == 'SUCCESS':
                            valid_runs += 1

                            # Sensing Comparison
                            sense_a = data_a['sensing']
                            sense_b = data_b['sensing']
                            if sense_a < sense_b:
                                a_sense_wins += 1
                            elif sense_b < sense_a:
                                b_sense_wins += 1
                            else:
                                a_sense_wins += 1
                                b_sense_wins += 1
                                sense_ties += 1

                            # Time Comparison
                            time_a = data_a['time']
                            time_b = data_b['time']
                            if time_a < time_b:
                                a_time_wins += 1
                            elif time_b < time_a:
                                b_time_wins += 1
                            else:
                                a_time_wins += 1
                                b_time_wins += 1
                                time_ties += 1

                    f.write(f"[{algo_a} vs {algo_b}] (Shared Valid Runs: {valid_runs})\n")
                    if valid_runs > 0:
                        f.write(
                            f"  SENSING Winner: {algo_a} ({a_sense_wins}), {algo_b} ({b_sense_wins}) [Exact Ties: {sense_ties}]\n")
                        f.write(
                            f"  TIME Winner:    {algo_a} ({a_time_wins}), {algo_b} ({b_time_wins}) [Exact Ties: {time_ties}]\n")
                    else:
                        f.write("  (No common successful runs to compare)\n")
                    f.write("\n")

        print(f"Summary generated at: {self.summary_output_file}")


if __name__ == "__main__":
    # Assuming algorithms are correctly imported
    from algorithms.AStar import AStar
    from algorithms.MxaStar import MxaStar
    from algorithms.MxaStarLE import MxaStarLE
    from algorithms.MxbaeStar import MxbaeStar

    # 1. Configure the benchmark params
    ALGORITHMS = [MxaStar, AStar]
    MAP_TYPES = ["City"] #["City", "random", "room"]

    runner = BenchmarkRunner(
        algorithms=ALGORITHMS,
        map_types=MAP_TYPES,
        maps_per_type=1,
        map_selection_mode="sequential",  # Picks first N maps alphabetically
        scenario_step=100,  # Sample every 50th scenario in the .scen file
        max_scenarios_per_map=5,  # Limit to a maximum of n scenarios per map (set to None for no limit)
        timeout_seconds=300  # 5 Minutes per run
    )

    # 2. Fire the execution
    runner.execute()