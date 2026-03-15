import time
from core.csv_logger import CSVLogger
from core.scen_parser import ScenParser
# 1. Imported the 3D loader!
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array
import os

class FastRunner:
    def __init__(self, csv_filename="results.csv", timeout_seconds=600):
        self.logger = CSVLogger(csv_filename)
        self.timeout = timeout_seconds

    # 2. Added dimensions=None to the signature
    def run_single(self, instance_id, map_name, grid_map, start_pos, goal_pos, AlgorithmClass, dimensions=None):
        """Runs a single algorithm on a single map headlessly. Dimension-agnostic."""
        print(f"Running {AlgorithmClass.__name__} | Map: {map_name} | Inst: {instance_id}...", end="", flush=True)

        # 3. Pass dimensions to the algorithm constructor
        algo = AlgorithmClass(grid_map, start_pos, goal_pos, dimensions=dimensions)
        algo.visualize = False  # Turn off Pygame yields!

        # Get start nodes ready (Assuming Node class is imported)
        from core.data_structures.Node import Node
        vs, vg = Node(start_pos), Node(goal_pos)

        # Execute with High-Res Timer
        start_time = time.perf_counter()

        generator = algo.search(vs, vg)
        final_state = None

        try:
            while True:
                # Timeout Check
                if time.perf_counter() - start_time > self.timeout:
                    print(" [TIMEOUT]")
                    final_state = {'cost': 'TIMEOUT', 'path': []}
                    break

                final_state = next(generator)

                # If the algorithm yields a final path, we stop
                if final_state and final_state.get('path'):
                    break

        except StopIteration as e:
            # Generator finished (either no path found, or algo returns instead of yields)
            if e.value:  # If algorithm returns the state at the end
                final_state = e.value

        end_time = time.perf_counter()
        elapsed_time = end_time - start_time

        # Compile Statistics
        cost = final_state.get('cost', -1) if final_state else -1

        data = {
            'instance': instance_id,
            'algorithm': AlgorithmClass.__name__,
            'map': map_name,
            # 4. Dimension-agnostic tuple formatting
            'start': "_".join(map(str, start_pos)),
            'goal': "_".join(map(str, goal_pos)),
            'cost': cost,
            'start_h': getattr(algo, 'start_h', 0),
            'time': round(elapsed_time, 5),  # 5 decimal places for microsecond accuracy
            'generated': getattr(algo, 'nodes_generated', 0),
            'expanded': getattr(algo, 'nodes_expanded', 0),
            'expanded_forward': getattr(algo, 'expanded_f', 0),
            'expanded_backward': getattr(algo, 'expanded_b', 0),

            # Complex sizes
            'walls_added': len(getattr(algo, 'wall_list', [])),
            'sensing': len(getattr(algo, 'sensing', [])),

            # Oracle & Bidirectional Stats
            'lazy_switch': getattr(algo, 'lazy_switch', 0),
            'local_generated': getattr(algo, 'local_generated', 0),
            'local_expanded': getattr(algo, 'local_expanded', 0),
            'local_walls': getattr(algo, 'local_walls', 0),
            'direction_flip_count': getattr(algo, 'direction_flip_count', 0)
        }

        # Save and return
        self.logger.log_result(data)

        status = f"Cost: {cost}" if cost != 'TIMEOUT' else "TIMEOUT"
        print(f" Done ({elapsed_time:.3f}s) | {status}")

        return data

    def run_batch(self, scen_file_path, maps_directory, algorithms_to_test: list):
        """
        Reads a .scen file and runs a list of algorithms on every scenario.
        Automatically handles 2D and 3D scenarios.
        """
        print(f"--- Starting Batch Run: {scen_file_path} ---")
        scenarios = ScenParser.parse(scen_file_path)
        print(f"Found {len(scenarios)} scenarios.")

        map_cache = {}  # Cache maps to avoid disk I/O bottlenecks

        for scen in scenarios:
            map_name = scen['map_file']
            map_path = os.path.join(maps_directory, map_name)
            is_3d = scen.get('is_3d', False)

            # 5. Load map dynamically based on dimension
            if map_name not in map_cache:
                try:
                    if is_3d:
                        grid, dims = load_3d_vxl_to_1d_array(map_path)
                        map_cache[map_name] = (grid, dims)
                    else:
                        grid = load_map_to_grid(map_path)
                        dims = (len(grid[0]) if grid else 0, len(grid))
                        map_cache[map_name] = (grid, dims)
                except FileNotFoundError:
                    print(f"Skipping scenario {scen['id']} - Map {map_name} not found.")
                    continue

            grid_map, dimensions = map_cache[map_name]

            # 6. Extract Start/Goal positions dynamically
            if is_3d:
                start_pos = (scen['start_col'], scen['start_row'], scen['start_z'])
                goal_pos = (scen['goal_col'], scen['goal_row'], scen['goal_z'])
            else:
                start_pos = (scen['start_col'], scen['start_row'])
                goal_pos = (scen['goal_col'], scen['goal_row'])

            print(
                f"\n[Scenario {scen['id']}] Map: {map_name} | Start: {start_pos} | Goal: {goal_pos} | Optimal: {scen['optimal_cost']}")

            # Run every algorithm on this specific scenario
            for AlgoClass in algorithms_to_test:
                self.run_single(
                    instance_id=scen['id'],
                    map_name=map_name,
                    grid_map=grid_map,
                    start_pos=start_pos,
                    goal_pos=goal_pos,
                    AlgorithmClass=AlgoClass,
                    dimensions=dimensions # Pass the dimensions down!
                )