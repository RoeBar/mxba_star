import time

from algorithms.SearchAlgorithm import AlgorithmTimeout
from core.csv_logger import CSVLogger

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
        algo.deadline = start_time + self.timeout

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
        except AlgorithmTimeout:
            print(" [TIMEOUT]")
            final_state = {'cost': 'TIMEOUT', 'path': []}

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
